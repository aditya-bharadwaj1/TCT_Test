from datetime import datetime, timezone
from models import db

class BatchConfig(db.Model):
    __tablename__ = 'batch_config'

    batch_config_id = db.Column(db.Integer, primary_key=True)
    purpose_code = db.Column(db.String(100), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    duration = db.Column(db.Integer)
    interval = db.Column(db.String(50))
    status = db.Column(db.String(50), nullable=False)
    last_run_datetime = db.Column(db.DateTime(timezone=True))
    reference_folder = db.Column(db.String(255))
    comments = db.Column(db.String(500))
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))