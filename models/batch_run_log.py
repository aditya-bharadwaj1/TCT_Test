from datetime import datetime, timezone
from models import db

class BatchRunLog(db.Model):
    __tablename__ = 'batch_run_log'

    batch_id = db.Column(db.Integer, primary_key=True)
    batch_config_id = db.Column(db.Integer, db.ForeignKey('batch_config.batch_config_id'), nullable=False)
    start_datetime = db.Column(db.DateTime(timezone=True), nullable=False)
    end_datetime = db.Column(db.DateTime(timezone=True))
    total_execution_time_in_minutes = db.Column(db.Integer)
    status = db.Column(db.String(50), nullable=False)
    user_id = db.Column(db.Integer, nullable=False)
    error_log = db.Column(db.String(1000))
    reference_folder = db.Column(db.String(255))
    total_rows = db.Column(db.Integer)
    processed_rows = db.Column(db.Integer)
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    