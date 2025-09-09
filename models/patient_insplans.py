from models.user import db
from models.patient import Patient  # 👈 import the table you're referencing
from models.insplan import InsPlan
from models.user import User  # assuming users table defined here

from datetime import datetime, timezone

class PatientInsPlans(db.Model):
    __tablename__ = 'patient_insplans'

    patientinsuranceid = db.Column(db.Integer, primary_key=True, autoincrement=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.patient_id'))
    insplan = db.Column(db.Integer, db.ForeignKey('insplan.plannum'))
    comments = db.Column(db.String(100))
    isactive = db.Column(db.Boolean, default=True)
    datejoined = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))