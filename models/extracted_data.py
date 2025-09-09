# from datetime import datetime, timezone
# from models import db


# class ExtractedData(db.Model):
#     __tablename__ = 'extracted_data'

#     extracted_data_id = db.Column(db.Integer, primary_key=True)
#     fileuploadid = db.Column(db.Integer, db.ForeignKey('fileupload.fileuploadid'))
#     field_name = db.Column(db.String(255))
#     field_value = db.Column(db.Text)
#     batch_log_id = db.Column(db.Integer, db.ForeignKey('batch_log.id'), nullable=False)
#     input_type = db.Column(db.String(50), nullable=False)  # 'pdf', 'fax', 'call_recording'
#     provider_id = db.Column(db.Integer, db.ForeignKey('insurance_providers.insuranceproviderid'), nullable=False)
#     confidence_score = db.Column(db.Numeric(5, 2))
#     status = db.Column(db.String(50), default='processed')
#     action_type = db.Column(db.String(50), default='extraction')
#     created_at = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
#     updated_at = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
#     provider = db.relationship('InsuranceProvider', backref='extracted_data')
#     batch_log_entry = db.relationship('BatchLog', backref='extracted_data')
from datetime import datetime, timezone
from models import db


class ExtractedData(db.Model):
    __tablename__ = 'extracted_data'

    extracted_data_id = db.Column(db.Integer, primary_key=True)
    fileuploadid = db.Column(db.Integer, db.ForeignKey('fileupload.fileuploadid'))
    field_name = db.Column(db.String(255))
    field_value = db.Column(db.Text)
    batch_log_id = db.Column(db.Integer, db.ForeignKey('batch_log.id'), nullable=True)  # Link to individual batch log entry
    input_type = db.Column(db.String(50), nullable=False)  # 'pdf', 'fax'
    provider_id = db.Column(db.Integer, db.ForeignKey('insurance_providers.insuranceproviderid'), nullable=False)
    confidence_score = db.Column(db.Numeric(5, 2))
    status = db.Column(db.String(50), default='processed')
    action_type = db.Column(db.String(50), default='extraction')
    created_at = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    
    # Relationships
    provider = db.relationship('InsuranceProvider', backref='extracted_data')
    batch_log_entry = db.relationship('BatchLog', backref='extracted_data', foreign_keys=[batch_log_id])
    file_upload = db.relationship('FileUpload', backref='extracted_data')