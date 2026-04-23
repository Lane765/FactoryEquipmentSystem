"""
Predictive maintenance utilities.
"""
import json
import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import joblib
import numpy as np
import pandas as pd
from flask import current_app

from database.models import Equipment, MLModel, MonitoringData, PredictionResult, db


MODEL_FRAME_COLUMNS_10 = [
    'temp_mean',
    'temp_max',
    'temp_std',
    'vibration_mean',
    'vibration_max',
    'vibration_std',
    'speed_mean',
    'speed_std',
    'current_mean',
    'current_std',
]

MODEL_FRAME_COLUMNS_17 = MODEL_FRAME_COLUMNS_10 + [
    'delta_temp',
    'delta_vibration',
    'current_cv',
    'speed_cv',
    'temp_over_thr',
    'vib_over_thr',
    'curstd_over_thr',
]

MODEL_CACHE = {
    'key': None,
    'instance': None,
}


class PredictiveMaintenanceModel:
    def __init__(self, model_path=None, model_version='rule-based-v1', model_name='Rule Based Fallback'):
        self.model = None
        self.model_path = model_path
        self.model_version = model_version
        self.model_name = model_name
        self.model_loaded = False
        self.framework = 'sklearn'
        self.n_features_in_ = None

        if model_path and os.path.exists(model_path):
            self.load_model(model_path)

    def load_model(self, model_path):
        try:
            ext = os.path.splitext(model_path)[1].lower()
            if ext in ['.pt', '.pth']:
                try:
                    import torch
                    self.model = torch.jit.load(model_path, map_location='cpu')
                    self.framework = 'pytorch'
                    self.model_loaded = True
                    self.n_features_in_ = None
                    return True
                except Exception as exc:
                    print(f'Failed to load PyTorch model: {exc}')
                    return False

            self.model = joblib.load(model_path)
            self.framework = 'sklearn'
            self.model_loaded = True
            self.n_features_in_ = getattr(self.model, 'n_features_in_', None)
            return True
        except Exception as exc:
            print(f'Failed to load model: {exc}')
            return False

    @staticmethod
    def _coerce_number(value):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if not np.isfinite(number):
            return None
        return number

    @staticmethod
    def _safe_ratio(numerator, denominator):
        if denominator in (None, 0):
            return 0.0
        return float(numerator) / float(denominator)

    @staticmethod
    def _clip_probability(value):
        return float(np.clip(value, 0.01, 0.99))

    def _nominal_voltage(self, equipment):
        if equipment and equipment.category == 'Conveying Equipment':
            return 220.0
        return 380.0

    def _default_signal_value(self, equipment, field_name):
        fallback_defaults = {
            'temperature': 45.0,
            'vibration': 2.0,
            'speed': 1500.0,
            'current': 8.0,
            'voltage': self._nominal_voltage(equipment),
        }

        if not equipment:
            return fallback_defaults.get(field_name, 0.0)

        current_params = equipment.current_params or {}
        warning_thresholds = equipment.warning_thresholds or {}
        standard_params = equipment.standard_params or {}

        current_candidate = self._coerce_number(current_params.get(field_name))
        if current_candidate is not None:
            return current_candidate

        threshold_scale = {
            'temperature': 0.75,
            'vibration': 0.55,
            'speed': 0.6,
            'current': 0.6,
        }
        standard_key_map = {
            'temperature': 'temperature_max',
            'vibration': 'vibration_max',
            'speed': 'speed_max',
            'current': 'current_max',
            'voltage': 'voltage_max',
        }

        threshold_candidate = self._coerce_number(warning_thresholds.get(field_name))
        if threshold_candidate is not None:
            return threshold_candidate * threshold_scale.get(field_name, 1.0)

        standard_candidate = self._coerce_number(standard_params.get(standard_key_map.get(field_name)))
        if standard_candidate is not None:
            return standard_candidate * threshold_scale.get(field_name, 1.0)

        return fallback_defaults.get(field_name, 0.0)

    def _sanitize_numeric_frame(self, frame, equipment):
        numeric_columns = ['temperature', 'vibration', 'speed', 'current', 'voltage']
        sanitized = frame.copy()

        for column in numeric_columns:
            sanitized[column] = pd.to_numeric(sanitized[column], errors='coerce')
            if sanitized[column].notna().any():
                fill_value = float(sanitized[column].median())
            else:
                fill_value = self._default_signal_value(equipment, column)
            sanitized[column] = sanitized[column].fillna(fill_value)

        return sanitized

    def _sanitize_feature_map(self, features):
        sanitized = {}
        for key, value in features.items():
            numeric_value = self._coerce_number(value)
            sanitized[key] = numeric_value if numeric_value is not None else 0.0
        return sanitized

    def _load_equipment_bundle(self, equipment_id, hours=24):
        equipment = Equipment.query.get(equipment_id)
        if not equipment:
            return None

        cutoff_time = datetime.now() - timedelta(hours=hours)
        history = MonitoringData.query.filter(
            MonitoringData.equipment_id == equipment_id,
            MonitoringData.timestamp >= cutoff_time,
        ).order_by(MonitoringData.timestamp.asc()).all()

        latest = history[-1] if history else None
        if latest is None:
            latest = MonitoringData.query.filter_by(
                equipment_id=equipment_id
            ).order_by(MonitoringData.timestamp.desc()).first()

        if not history:
            if latest is not None:
                history = [latest]
            else:
                current_params = equipment.current_params or {}
                pseudo_row = SimpleNamespace(
                    temperature=current_params.get('temperature'),
                    vibration=current_params.get('vibration'),
                    speed=current_params.get('speed'),
                    current=current_params.get('current'),
                    voltage=current_params.get('voltage'),
                    timestamp=datetime.now(),
                )
                history = [pseudo_row]
                latest = pseudo_row

        frame = pd.DataFrame(
            [
                {
                    'temperature': getattr(row, 'temperature', None),
                    'vibration': getattr(row, 'vibration', None),
                    'speed': getattr(row, 'speed', None),
                    'current': getattr(row, 'current', None),
                    'voltage': getattr(row, 'voltage', None),
                    'timestamp': getattr(row, 'timestamp', None),
                }
                for row in history
            ]
        )

        if frame.empty:
            return None

        frame = self._sanitize_numeric_frame(frame, equipment)
        thresholds = equipment.warning_thresholds or {}
        nominal_voltage = self._nominal_voltage(equipment)
        eps = 1e-6

        temp_thr = float(thresholds.get('temperature', 70.0))
        vib_thr = float(thresholds.get('vibration', 4.0))
        current_thr = float(thresholds.get('current', 15.0))
        speed_thr = float(thresholds.get('speed', max(frame['speed'].max(), 1.0)))
        current_std_thr = float(thresholds.get('current_std', 2.5))

        features = {
            'temp_mean': float(frame['temperature'].mean()),
            'temp_max': float(frame['temperature'].max()),
            'temp_std': float(frame['temperature'].std(ddof=0)),
            'vibration_mean': float(frame['vibration'].mean()),
            'vibration_max': float(frame['vibration'].max()),
            'vibration_std': float(frame['vibration'].std(ddof=0)),
            'speed_mean': float(frame['speed'].mean()),
            'speed_std': float(frame['speed'].std(ddof=0)),
            'current_mean': float(frame['current'].mean()),
            'current_std': float(frame['current'].std(ddof=0)),
            'voltage_mean': float(frame['voltage'].mean()),
            'voltage_max': float(frame['voltage'].max()),
            'voltage_min': float(frame['voltage'].min()),
            'voltage_std': float(frame['voltage'].std(ddof=0)),
            'delta_temp': float(frame['temperature'].max() - frame['temperature'].mean()),
            'delta_vibration': float(frame['vibration'].max() - frame['vibration'].mean()),
            'current_cv': float(frame['current'].std(ddof=0) / (frame['current'].mean() + eps)),
            'speed_cv': float(frame['speed'].std(ddof=0) / (frame['speed'].mean() + eps)),
            'temp_over_thr': int(float(frame['temperature'].max()) > temp_thr),
            'vib_over_thr': int(float(frame['vibration'].max()) > vib_thr),
            'curstd_over_thr': int(float(frame['current'].std(ddof=0)) > current_std_thr),
            'temp_ratio': self._safe_ratio(frame['temperature'].mean(), temp_thr),
            'vibration_ratio': self._safe_ratio(frame['vibration'].mean(), vib_thr),
            'current_ratio': self._safe_ratio(frame['current'].mean(), current_thr),
            'speed_ratio': self._safe_ratio(frame['speed'].mean(), speed_thr),
            'voltage_deviation_ratio': abs(float(frame['voltage'].mean()) - nominal_voltage) / max(nominal_voltage, 1.0),
            'data_points': int(len(frame.index)),
        }
        features = self._sanitize_feature_map(features)

        if self.n_features_in_ == 17:
            model_columns = MODEL_FRAME_COLUMNS_17
        else:
            model_columns = MODEL_FRAME_COLUMNS_10
        ordered = {column: features.get(column, 0.0) for column in model_columns}
        model_frame = pd.DataFrame([ordered]).replace([np.inf, -np.inf], 0.0).fillna(0.0)

        return {
            'equipment': equipment,
            'latest': latest,
            'history': history,
            'history_frame': frame,
            'features': features,
            'model_frame': model_frame,
        }

    def prepare_features(self, equipment_id, hours=24):
        bundle = self._load_equipment_bundle(equipment_id, hours=hours)
        if not bundle:
            return None
        return bundle['model_frame']

    def _calculate_rule_based_probability(self, bundle):
        features = bundle['features']
        latest = bundle['latest']
        latest_temperature = self._coerce_number(getattr(latest, 'temperature', None)) or features['temp_mean']
        latest_vibration = self._coerce_number(getattr(latest, 'vibration', None)) or features['vibration_mean']
        latest_current = self._coerce_number(getattr(latest, 'current', None)) or features['current_mean']
        latest_voltage = self._coerce_number(getattr(latest, 'voltage', None)) or features['voltage_mean']

        risk = 0.05
        risk += max(features['temp_ratio'] - 0.8, 0.0) * 0.35
        risk += max(features['vibration_ratio'] - 0.7, 0.0) * 0.40
        risk += max(features['current_ratio'] - 0.75, 0.0) * 0.25
        risk += min(features['current_cv'], 1.0) * 0.18
        risk += min(features['speed_cv'] * 1.5, 1.0) * 0.10
        risk += min(features['voltage_deviation_ratio'] * 4.0, 1.0) * 0.15

        severe_signals = 0
        if latest_temperature >= features['temp_mean'] and features['temp_over_thr']:
            severe_signals += 1
        if latest_vibration >= features['vibration_mean'] and features['vib_over_thr']:
            severe_signals += 1
        if latest_current >= features['current_mean'] and features['current_ratio'] > 1.0:
            severe_signals += 1
        if abs(latest_voltage - self._nominal_voltage(bundle['equipment'])) / max(self._nominal_voltage(bundle['equipment']), 1.0) > 0.08:
            severe_signals += 1
        if severe_signals >= 2:
            risk += 0.10
        if severe_signals >= 3:
            risk += 0.10

        if bundle['equipment'].status == 'warning':
            risk += 0.05
        elif bundle['equipment'].status == 'fault':
            risk += 0.12

        return self._clip_probability(risk)

    def _apply_live_signal_adjustments(self, bundle, fault_probability):
        features = bundle['features']
        equipment = bundle['equipment']
        adjusted = fault_probability

        if features['temp_ratio'] > 1.0:
            adjusted += min((features['temp_ratio'] - 1.0) * 0.08, 0.10)
        if features['vibration_ratio'] > 1.0:
            adjusted += min((features['vibration_ratio'] - 1.0) * 0.10, 0.12)
        if features['current_ratio'] > 1.0:
            adjusted += min((features['current_ratio'] - 1.0) * 0.06, 0.08)
        if features['voltage_deviation_ratio'] > 0.05:
            adjusted += min(features['voltage_deviation_ratio'] * 0.30, 0.10)

        if (
            equipment.status == 'normal'
            and features['temp_ratio'] < 0.9
            and features['vibration_ratio'] < 0.9
            and features['current_ratio'] < 0.9
            and features['voltage_deviation_ratio'] < 0.03
        ):
            adjusted = min(adjusted, 0.32)

        return self._clip_probability(adjusted)

    def _estimate_remaining_life(self, fault_probability, features):
        health_margin = max(0.0, 1.0 - fault_probability)
        signal_penalty = min(
            1.0,
            (features['temp_ratio'] - 1.0 if features['temp_ratio'] > 1.0 else 0.0)
            + (features['vibration_ratio'] - 1.0 if features['vibration_ratio'] > 1.0 else 0.0)
            + features['voltage_deviation_ratio'],
        )
        base_life = 48 + (health_margin ** 2) * 1800
        adjusted_life = base_life * (1.0 - 0.45 * signal_penalty)
        return max(12, int(round(adjusted_life)))

    def _prediction_confidence(self, fault_probability, features):
        signal_strength = min(
            1.0,
            abs(fault_probability - 0.5) * 1.6
            + max(features['vibration_ratio'] - 1.0, 0.0) * 0.4
            + max(features['temp_ratio'] - 1.0, 0.0) * 0.2,
        )
        completeness = min(features.get('data_points', 1) / 8.0, 1.0)
        confidence = 55 + signal_strength * 35 + completeness * 10
        return round(min(confidence, 99.0), 2)

    def _identify_component(self, equipment, features):
        components = []
        thresholds = equipment.warning_thresholds or {}
        temp_thr = float(thresholds.get('temperature', 70.0))
        vib_thr = float(thresholds.get('vibration', 4.0))
        current_thr = float(thresholds.get('current', 15.0))

        if features['temp_max'] > temp_thr:
            components.append('Cooling System')
        if features['vibration_max'] > vib_thr:
            components.append('Bearing')
        if features['current_mean'] > current_thr or features['current_std'] > float(thresholds.get('current_std', 2.0)):
            components.append('Motor')
        if features['voltage_deviation_ratio'] > 0.06:
            components.append('Power Supply')

        if not components:
            return 'No obvious anomaly'
        return ', '.join(components)

    def _harmonize_prediction(self, equipment, fault_probability, suspected_component):
        if suspected_component == 'No obvious anomaly':
            if fault_probability >= 0.65:
                suspected_component = 'Anomaly trend detected, component not isolated'
            elif fault_probability >= 0.35:
                suspected_component = 'No isolated component, continue focused monitoring'

        if equipment and equipment.status == 'fault':
            fault_probability = max(fault_probability, 0.7)
        elif equipment and equipment.status == 'warning':
            fault_probability = max(fault_probability, 0.45)

        return self._clip_probability(fault_probability), suspected_component

    def _generate_recommendation(self, fault_probability, remaining_life):
        if fault_probability < 0.2:
            return 'Equipment is healthy. Continue routine maintenance as planned.'
        if fault_probability < 0.4:
            return 'Current readings remain within a safe band. Continue focused monitoring of key signals.'
        if fault_probability < 0.6:
            return 'A mild degradation trend was detected. Schedule a preventive inspection if the trend continues.'
        if fault_probability < 0.8:
            return f'Risk is elevated. Arrange maintenance within {remaining_life} hours to avoid an unexpected shutdown.'
        return f'Risk is critical. Stop the equipment for inspection. Estimated remaining run time: {remaining_life} hours.'

    def _build_prediction_payload(self, bundle, fault_probability):
        fault_probability = self._clip_probability(fault_probability)
        remaining_life = self._estimate_remaining_life(fault_probability, bundle['features'])
        suspected_component = self._identify_component(bundle['equipment'], bundle['features'])
        fault_probability, suspected_component = self._harmonize_prediction(
            bundle['equipment'],
            fault_probability,
            suspected_component,
        )
        return {
            'fault_probability': round(fault_probability * 100, 2),
            'fault_prediction': bool(fault_probability >= 0.5),
            'remaining_life': remaining_life,
            'suspected_component': suspected_component,
            'confidence': self._prediction_confidence(fault_probability, bundle['features']),
            'recommendation': self._generate_recommendation(fault_probability, remaining_life),
            'model_version': self.model_version,
            'model_name': self.model_name,
        }

    def _simulate_prediction(self, bundle):
        fault_probability = self._calculate_rule_based_probability(bundle)
        return self._build_prediction_payload(bundle, fault_probability)

    def predict_fault(self, equipment_id):
        bundle = self._load_equipment_bundle(equipment_id)
        if not bundle:
            return {'error': 'Equipment not found or monitoring data is unavailable'}

        if not self.model_loaded:
            prediction = self._simulate_prediction(bundle)
            prediction['equipment_id'] = equipment_id
            return prediction

        try:
            features = bundle['model_frame']
            if self.framework == 'pytorch':
                import torch

                x_tensor = torch.tensor(features.values, dtype=torch.float32)
                with torch.no_grad():
                    output = self.model(x_tensor)
                if hasattr(output, 'shape') and (output.shape[-1] == 1 or output.ndim == 1):
                    fault_probability = float(torch.sigmoid(output.squeeze()).item())
                else:
                    fault_probability = float(torch.softmax(output, dim=-1)[0, 1].item())
            else:
                x_values = features.values
                if hasattr(self.model, 'predict_proba'):
                    fault_probability = float(self.model.predict_proba(x_values)[0][1])
                else:
                    predicted = float(self.model.predict(x_values)[0])
                    fault_probability = 0.8 if predicted >= 1 else 0.2

            fault_probability = self._apply_live_signal_adjustments(bundle, fault_probability)
            prediction = self._build_prediction_payload(bundle, fault_probability)
            prediction['equipment_id'] = equipment_id
            return prediction
        except Exception as exc:
            print(f'Prediction failed: {exc}')
            return {'error': str(exc)}

    def batch_predict(self, equipment_ids):
        results = []
        for equipment_id in equipment_ids:
            result = self.predict_fault(equipment_id)
            result['equipment_id'] = equipment_id
            results.append(result)
        return results

    def save_prediction_result(self, equipment_id, prediction, model_version=None):
        if 'error' in prediction:
            return False

        result = PredictionResult(
            equipment_id=equipment_id,
            model_version=model_version or prediction.get('model_version') or self.model_version,
            fault_probability=prediction.get('fault_probability', 0),
            remaining_life=prediction.get('remaining_life', 0),
            suspected_component=prediction.get('suspected_component', ''),
            confidence=prediction.get('confidence', 0),
            recommendation=prediction.get('recommendation', ''),
        )
        db.session.add(result)
        db.session.commit()
        return True


def _load_metrics_map(model_folder):
    metrics_path = os.path.join(model_folder, 'metrics.json')
    if not os.path.exists(metrics_path):
        return {}
    try:
        with open(metrics_path, 'r', encoding='utf-8') as handle:
            metrics_payload = json.load(handle)
    except Exception:
        return {}
    return metrics_payload.get('metrics', {})


def _resolve_row_path(model_folder, row):
    if not row or not row.file_path:
        return None
    if os.path.isabs(row.file_path):
        return row.file_path
    return os.path.join(model_folder, row.file_path)


def _build_row_version(row, row_path):
    stem = os.path.splitext(os.path.basename(row_path))[0]
    if row and row.version:
        return f'{row.version}@{stem}'
    if row and row.id:
        return f'row-{row.id}@{stem}'
    return stem


def _pick_best_local_model(model_folder):
    metrics_map = _load_metrics_map(model_folder)
    candidates = []
    for filename, metrics in metrics_map.items():
        candidate_path = os.path.join(model_folder, filename)
        if os.path.exists(candidate_path):
            candidates.append(
                {
                    'path': candidate_path,
                    'version': f'auto-{os.path.splitext(filename)[0]}',
                    'name': os.path.splitext(filename)[0],
                    'accuracy': float(metrics.get('accuracy', 0.0) or 0.0),
                    'source': 'metrics',
                }
            )

    if candidates:
        return sorted(candidates, key=lambda item: item['accuracy'], reverse=True)[0]

    fallback_names = [
        'fault_prediction_model_rf.pkl',
        'fault_prediction_model_lr.pkl',
        'fault_prediction_model_et.pkl',
        'fault_prediction_model.pkl',
    ]
    for filename in fallback_names:
        candidate_path = os.path.join(model_folder, filename)
        if os.path.exists(candidate_path):
            return {
                'path': candidate_path,
                'version': f'auto-{os.path.splitext(filename)[0]}',
                'name': os.path.splitext(filename)[0],
                'accuracy': None,
                'source': 'fallback',
            }
    return None


def _resolve_model_descriptor():
    model_folder = current_app.config.get('ML_MODEL_FOLDER')
    active = MLModel.query.filter_by(is_active=True).order_by(MLModel.updated_at.desc()).first()

    if active:
        active_path = _resolve_row_path(model_folder, active)
        active_file = os.path.basename(active_path) if active_path else ''
        if active_path and os.path.exists(active_path) and active_file != 'fault_prediction_model.pkl':
            return {
                'path': active_path,
                'version': _build_row_version(active, active_path),
                'name': os.path.splitext(active_file)[0],
                'source': 'active',
            }

    ranked_rows = MLModel.query.order_by(
        MLModel.is_active.desc(),
        MLModel.accuracy.desc().nullslast(),
        MLModel.updated_at.desc(),
    ).all()
    for row in ranked_rows:
        row_path = _resolve_row_path(model_folder, row)
        if row_path and os.path.exists(row_path) and os.path.basename(row_path) != 'fault_prediction_model.pkl':
            return {
                'path': row_path,
                'version': _build_row_version(row, row_path),
                'name': os.path.splitext(os.path.basename(row_path))[0],
                'source': 'registered',
            }

    best_local = _pick_best_local_model(model_folder)
    if best_local:
        return best_local

    if active:
        active_path = _resolve_row_path(model_folder, active)
        if active_path and os.path.exists(active_path):
            return {
                'path': active_path,
                'version': _build_row_version(active, active_path),
                'name': os.path.splitext(os.path.basename(active_path))[0],
                'source': 'active-default',
            }

    return {
        'path': None,
        'version': 'rule-based-v1',
        'name': 'Rule Based Fallback',
        'source': 'rule-based',
    }


def get_model_instance():
    descriptor = _resolve_model_descriptor()
    path = descriptor.get('path')
    mtime = os.path.getmtime(path) if path and os.path.exists(path) else None
    cache_key = (path, descriptor.get('version'), mtime)

    if MODEL_CACHE['key'] == cache_key and MODEL_CACHE['instance'] is not None:
        return MODEL_CACHE['instance']

    instance = PredictiveMaintenanceModel(
        model_path=path,
        model_version=descriptor.get('version') or 'rule-based-v1',
        model_name=descriptor.get('name') or 'Rule Based Fallback',
    )

    if not instance.model_loaded:
        instance.model_version = 'rule-based-v1'
        instance.model_name = 'Rule Based Fallback'

    MODEL_CACHE['key'] = cache_key
    MODEL_CACHE['instance'] = instance
    return instance


def check_equipment_status(equipment):
    warnings = []
    status = 'normal'

    latest_data = MonitoringData.query.filter_by(
        equipment_id=equipment.id
    ).order_by(MonitoringData.timestamp.desc()).first()

    if not latest_data:
        return {'status': 'unknown', 'warnings': ['No monitoring data is available']}

    thresholds = equipment.warning_thresholds or {}

    if latest_data.temperature and 'temperature' in thresholds and latest_data.temperature >= thresholds['temperature']:
        warnings.append(
            f'Temperature is too high: {latest_data.temperature} C '
            f'(threshold: {thresholds["temperature"]} C)'
        )
        status = 'warning'

    if latest_data.vibration and 'vibration' in thresholds and latest_data.vibration >= thresholds['vibration']:
        warnings.append(
            f'Vibration is above threshold: {latest_data.vibration} mm/s '
            f'(threshold: {thresholds["vibration"]} mm/s)'
        )
        status = 'warning'

    if latest_data.current and 'current' in thresholds and latest_data.current >= thresholds['current']:
        warnings.append(
            f'Current is above threshold: {latest_data.current} A '
            f'(threshold: {thresholds["current"]} A)'
        )
        status = 'warning'

    if latest_data.speed and 'speed' in thresholds and latest_data.speed >= thresholds['speed']:
        warnings.append(
            f'Speed is above threshold: {latest_data.speed} rpm '
            f'(threshold: {thresholds["speed"]} rpm)'
        )
        status = 'warning'

    nominal_voltage = 220.0 if equipment.category == 'Conveying Equipment' else 380.0
    voltage = PredictiveMaintenanceModel._coerce_number(latest_data.voltage)
    if voltage is not None and abs(voltage - nominal_voltage) / max(nominal_voltage, 1.0) > 0.08:
        warnings.append(
            f'Voltage deviates from nominal: {voltage} V '
            f'(nominal: {nominal_voltage} V)'
        )
        status = 'warning'

    return {
        'status': status,
        'warnings': warnings,
        'latest_data': {
            'temperature': latest_data.temperature,
            'vibration': latest_data.vibration,
            'speed': latest_data.speed,
            'current': latest_data.current,
            'voltage': latest_data.voltage,
            'timestamp': latest_data.timestamp,
        },
    }
