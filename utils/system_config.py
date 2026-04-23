from sqlalchemy.exc import SQLAlchemyError

from database.models import SystemConfig


SYSTEM_CONFIG_DEFAULTS = {
    'data_collection_interval': 10,
    'alert_methods': ['popup', 'sms'],
    'log_retention_days': 365,
    'auto_backup_time': '03:00',
    'ai_limit_operator': 20,
    'ai_limit_maintenance': 50,
    'ai_limit_admin': 100,
    'prediction_frequency_core': 1,
    'prediction_frequency_auxiliary': 4,
}


def _parse_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _parse_alert_methods(value, default):
    if not value:
        return list(default)
    methods = [item.strip() for item in str(value).split(',') if item.strip()]
    return methods or list(default)


def apply_system_config(app):
    app.config['DATA_COLLECTION_INTERVAL'] = SYSTEM_CONFIG_DEFAULTS['data_collection_interval']
    app.config['LOG_RETENTION_DAYS'] = SYSTEM_CONFIG_DEFAULTS['log_retention_days']
    app.config['BACKUP_TIME'] = SYSTEM_CONFIG_DEFAULTS['auto_backup_time']
    app.config['ALERT_METHODS'] = list(SYSTEM_CONFIG_DEFAULTS['alert_methods'])
    app.config['AI_DAILY_CALL_LIMIT'] = {
        'operator': SYSTEM_CONFIG_DEFAULTS['ai_limit_operator'],
        'maintenance': SYSTEM_CONFIG_DEFAULTS['ai_limit_maintenance'],
        'admin': SYSTEM_CONFIG_DEFAULTS['ai_limit_admin'],
    }
    app.config['PREDICTION_FREQUENCY'] = {
        'core': SYSTEM_CONFIG_DEFAULTS['prediction_frequency_core'],
        'auxiliary': SYSTEM_CONFIG_DEFAULTS['prediction_frequency_auxiliary'],
    }

    try:
        rows = SystemConfig.query.filter(SystemConfig.config_key.in_(SYSTEM_CONFIG_DEFAULTS.keys())).all()
    except SQLAlchemyError:
        return

    for row in rows:
        key = row.config_key
        value = row.config_value
        if key == 'data_collection_interval':
            app.config['DATA_COLLECTION_INTERVAL'] = _parse_int(value, SYSTEM_CONFIG_DEFAULTS[key])
        elif key == 'log_retention_days':
            app.config['LOG_RETENTION_DAYS'] = _parse_int(value, SYSTEM_CONFIG_DEFAULTS[key])
        elif key == 'auto_backup_time':
            app.config['BACKUP_TIME'] = value or SYSTEM_CONFIG_DEFAULTS[key]
        elif key == 'alert_methods':
            app.config['ALERT_METHODS'] = _parse_alert_methods(value, SYSTEM_CONFIG_DEFAULTS[key])
        elif key == 'ai_limit_operator':
            app.config['AI_DAILY_CALL_LIMIT']['operator'] = _parse_int(value, SYSTEM_CONFIG_DEFAULTS[key])
        elif key == 'ai_limit_maintenance':
            app.config['AI_DAILY_CALL_LIMIT']['maintenance'] = _parse_int(value, SYSTEM_CONFIG_DEFAULTS[key])
        elif key == 'ai_limit_admin':
            app.config['AI_DAILY_CALL_LIMIT']['admin'] = _parse_int(value, SYSTEM_CONFIG_DEFAULTS[key])
        elif key == 'prediction_frequency_core':
            app.config['PREDICTION_FREQUENCY']['core'] = _parse_int(value, SYSTEM_CONFIG_DEFAULTS[key])
        elif key == 'prediction_frequency_auxiliary':
            app.config['PREDICTION_FREQUENCY']['auxiliary'] = _parse_int(value, SYSTEM_CONFIG_DEFAULTS[key])
