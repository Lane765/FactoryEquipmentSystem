import os
import json
import joblib
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from train_simulated_models import simulate_dataset

def main():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    out_dir = os.path.join(base_dir, 'models', 'predictive')
    files = [
        'fault_prediction_model.pkl',
        'fault_prediction_model_rf.pkl',
        'fault_prediction_model_et.pkl',
        'fault_prediction_model_lr.pkl'
    ]
    df = simulate_dataset(5000, seed=123)
    cols17 = [
        'temp_mean','temp_max','temp_std',
        'vibration_mean','vibration_max','vibration_std',
        'speed_mean','speed_std',
        'current_mean','current_std',
        'delta_temp','delta_vibration','current_cv','speed_cv',
        'temp_over_thr','vib_over_thr','curstd_over_thr'
    ]
    cols10 = [
        'temp_mean','temp_max','temp_std',
        'vibration_mean','vibration_max','vibration_std',
        'speed_mean','speed_std',
        'current_mean','current_std'
    ]
    X17 = df[cols17].values
    X10 = df[cols10].values
    y = df['fault'].values

    metrics = {}
    for f in files:
        path = os.path.join(out_dir, f)
        if not os.path.exists(path):
            continue
        model = joblib.load(path)
        n = getattr(model, 'n_features_in_', X17.shape[1])
        X = X17 if n == X17.shape[1] else X10
        yp = model.predict(X)
        metrics[f] = {
            'accuracy': round(float(accuracy_score(y, yp)), 4),
            'precision': round(float(precision_score(y, yp)), 4),
            'recall': round(float(recall_score(y, yp)), 4),
            'f1_score': round(float(f1_score(y, yp)), 4)
        }

    summary = {
        'evaluated_on': 'simulated_dataset_5000_seed_123',
        'metrics': metrics
    }
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
