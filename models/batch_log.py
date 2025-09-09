# from datetime import datetime, timezone
# from models import db

# class BatchLog(db.Model):
#     __tablename__ = 'batch_log'

#     id = db.Column(db.Integer, primary_key=True)
#     batch_log_id = db.Column(db.Integer, db.ForeignKey('batch_run_log.batch_id'), nullable=False)
#     file_name = db.Column(db.String(255), nullable=False)
#     status = db.Column(db.String(50), nullable=False)
#     input_type = db.Column(db.String(50), nullable=False)  # 'pdf', 'fax', 'call_recording'
#     provider_id = db.Column(db.Integer, db.ForeignKey('insurance_providers.insuranceproviderid'), nullable=False)
#     error = db.Column(db.String(1000))
#     patient_id = db.Column(db.Integer)
#     insurance_verification_id = db.Column(db.Integer)
#     practice_id = db.Column(db.Integer)
#     start_date = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
#     last_modified = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))

#     provider = db.relationship('InsuranceProvider', backref='batch_logs')
from datetime import datetime, timezone
from models import db

class BatchLog(db.Model):
    __tablename__ = 'batch_log'

    id = db.Column(db.Integer, primary_key=True)
    batch_log_id = db.Column(db.Integer, db.ForeignKey('batch_run_log.batch_id'), nullable=False)  # This should receive batch_run_id
    file_name = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(50), nullable=False)
    input_type = db.Column(db.String(50), nullable=False)  # 'pdf', 'fax'
    provider_id = db.Column(db.Integer, db.ForeignKey('insurance_providers.insuranceproviderid'), nullable=False)
    error = db.Column(db.String(1000))
    patient_id = db.Column(db.Integer)
    practice_id = db.Column(db.Integer)
    start_date = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    # last_modified = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    # Relationships
    provider = db.relationship('InsuranceProvider', backref='batch_logs')
    batch_run = db.relationship('BatchRunLog', backref='batch_logs', foreign_keys=[batch_log_id])