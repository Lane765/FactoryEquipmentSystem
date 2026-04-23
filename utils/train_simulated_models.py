import os
import json
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier, GradientBoostingClassifier, StackingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
import joblib

def simulate_dataset(n_samples=18000, seed=42):
    rng = np.random.default_rng(seed)
    equipment_ids = rng.integers(1, 400, size=n_samples)
    core_ratio = 0.6
    is_core = rng.random(n_samples) < core_ratio

    temp_mean = rng.normal(52, 6, size=n_samples)
    temp_mean += np.where(is_core, 2.0, -0.5)
    temp_std = np.clip(rng.normal(2.5, 0.7, size=n_samples), 0.4, 5.5)
    temp_max = temp_mean + np.clip(rng.normal(9, 2.5, size=n_samples), 3, 18)

    vibration_mean = np.clip(rng.normal(2.2, 0.8, size=n_samples), 0.3, 6.5)
    vibration_mean += np.where(is_core, 0.2, -0.1)
    vibration_std = np.clip(rng.normal(0.65, 0.25, size=n_samples), 0.1, 2.2)
    vibration_max = vibration_mean + np.clip(rng.normal(1.3, 0.6, size=n_samples), 0.2, 4.0)

    speed_mean = np.clip(rng.normal(1600, 300, size=n_samples), 500, 4000)
    speed_mean += np.where(is_core, 100, 0)
    speed_std = np.clip(rng.normal(110, 40, size=n_samples), 20, 350)

    current_mean = np.clip(rng.normal(28, 8, size=n_samples), 5, 120)
    current_mean += np.where(is_core, 4.0, -1.0)
    current_std = np.clip(rng.normal(2.1, 0.9, size=n_samples), 0.2, 8.0)

    temp_thr = 70.0
    vib_thr = 4.0
    cur_std_thr = 2.5
    temp_term = np.clip((temp_max - temp_thr) / 20.0, 0, 1)
    vib_term = np.clip((vibration_max - vib_thr) / 3.0, 0, 1)
    cur_term = np.clip((current_std - cur_std_thr) / 5.0, 0, 1)
    noise = rng.normal(0, 0.03, size=n_samples)
    base = 0.08 + np.where(is_core, 0.08, 0.02)
    risk = base 
    risk += 0.70 * temp_term + 0.90 * vib_term + 0.60 * cur_term
    risk += 0.12 * (temp_std / 5.5) + 0.10 * (vibration_std / 2.2) + 0.06 * (speed_std / 350.0)
    risk += 0.20 * (temp_max > temp_thr) + 0.25 * (vibration_max > vib_thr) + 0.15 * (current_std > cur_std_thr)
    risk = np.clip(risk + noise, 0, 1)

    y = rng.random(n_samples) < risk

    df = pd.DataFrame({
        'temp_mean': temp_mean,
        'temp_max': temp_max,
        'temp_std': temp_std,
        'vibration_mean': vibration_mean,
        'vibration_max': vibration_max,
        'vibration_std': vibration_std,
        'speed_mean': speed_mean,
        'speed_std': speed_std,
        'current_mean': current_mean,
        'current_std': current_std,
        'fault': y.astype(int),
        'equipment_id': equipment_ids,
        'equipment_type': np.where(is_core, 'core', 'auxiliary')
    })
    eps = 1e-3
    df['delta_temp'] = df['temp_max'] - df['temp_mean']
    df['delta_vibration'] = df['vibration_max'] - df['vibration_mean']
    df['current_cv'] = df['current_std'] / (df['current_mean'] + eps)
    df['speed_cv'] = df['speed_std'] / (df['speed_mean'] + eps)
    df['temp_over_thr'] = (df['temp_max'] > temp_thr).astype(int)
    df['vib_over_thr'] = (df['vibration_max'] > vib_thr).astype(int)
    df['curstd_over_thr'] = (df['current_std'] > cur_std_thr).astype(int)
    return df

def train_and_eval(X, y, model, model_name, out_dir):
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=123, stratify=y)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)
    if hasattr(model, 'predict_proba'):
        y_prob = model.predict_proba(X_test)[:, 1]
    else:
        y_prob = y_pred.astype(float)
    acc = accuracy_score(y_test, y_pred)
    pre = precision_score(y_test, y_pred)
    rec = recall_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred)
    os.makedirs(out_dir, exist_ok=True)
    filename = f"fault_prediction_model_{model_name}.pkl"
    path = os.path.join(out_dir, filename)
    joblib.dump(model, path)
    return {
        'file': filename,
        'accuracy': round(float(acc), 4),
        'precision': round(float(pre), 4),
        'recall': round(float(rec), 4),
        'f1_score': round(float(f1), 4)
    }

def main():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    out_dir = os.path.join(base_dir, 'models', 'predictive')
    df = simulate_dataset()
    feature_cols = [
        'temp_mean','temp_max','temp_std',
        'vibration_mean','vibration_max','vibration_std',
        'speed_mean','speed_std',
        'current_mean','current_std',
        'delta_temp','delta_vibration','current_cv','speed_cv',
        'temp_over_thr','vib_over_thr','curstd_over_thr'
    ]
    X = df[feature_cols].values
    y = df['fault'].values

    from sklearn.ensemble import HistGradientBoostingClassifier
    models = {
        'rf': RandomForestClassifier(n_estimators=700, max_depth=None, min_samples_split=3, min_samples_leaf=2, max_features='sqrt', bootstrap=True, random_state=7, n_jobs=-1, class_weight='balanced'),
        'et': ExtraTreesClassifier(n_estimators=700, max_depth=None, random_state=7, n_jobs=-1, class_weight='balanced'),
        'lr': LogisticRegression(max_iter=5000, solver='lbfgs', class_weight='balanced'),
        'lr_scaled': Pipeline(steps=[('scaler', StandardScaler()), ('clf', LogisticRegression(max_iter=5000, solver='lbfgs', class_weight='balanced'))]),
        'hgb': HistGradientBoostingClassifier(learning_rate=0.06, max_depth=6, max_leaf_nodes=63, min_samples_leaf=15, max_iter=300, random_state=7),
        'gb': GradientBoostingClassifier(n_estimators=300, learning_rate=0.06, max_depth=3, subsample=0.8, random_state=7)
    }
    models['stk'] = StackingClassifier(estimators=[('rf', models['rf']), ('lr', models['lr_scaled'])], final_estimator=LogisticRegression(max_iter=2000))

    results = {}
    for name, mdl in models.items():
        res = train_and_eval(X, y, mdl, name, out_dir)
        results[name] = res

    best = max(results.items(), key=lambda kv: kv[1]['accuracy'])[0]
    best_path = os.path.join(out_dir, 'fault_prediction_model.pkl')
    joblib.dump(models[best], best_path)

    summary = {
        'output_dir': out_dir,
        'models': results,
        'default_active': "fault_prediction_model.pkl",
        'selected_by': 'accuracy',
        'best_model': best
    }
    with open(os.path.join(out_dir, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
