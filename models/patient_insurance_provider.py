
from models import db
from datetime import datetime

class PatientInsuranceProvider(db.Model):
    __tablename__ = 'patient_insurance_provider'

    patientinsuranceproviderid = db.Column(db.Integer, primary_key=True, autoincrement=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.patient_id'), nullable=False)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'))
    insuranceproviderid = db.Column(db.Integer, db.ForeignKey('insurance_providers.insuranceproviderid'), nullable=False)
    isactive = db.Column(db.Boolean, default=True)
    datejoined = db.Column(db.DateTime, default=datetime.utcnow)
    lastrenewed = db.Column(db.DateTime, default=datetime.utcnow)
    expirydate = db.Column(db.DateTime, default=datetime.utcnow)

    # Maintenance fields
    createddate = db.Column(db.DateTime, default=datetime.utcnow)
    lastupdateddate = db.Column(db.DateTime, default=datetime.utcnow)
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
