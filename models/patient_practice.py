from datetime import datetime, timezone
from models import db


class PatientPractice(db.Model):
    __tablename__ = 'patient_practice'

    patientpracticeid = db.Column(db.Integer, primary_key=True, autoincrement=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.patient_id'))
    practiceid = db.Column(db.Integer, db.ForeignKey('practice.practiceid'))
    practicepatientidentifier = db.Column(db.String(100))
    isactive = db.Column(db.Boolean, default=True)
    datejoined = db.Column(db.DateTime, default=datetime.now)
    currentyear = db.Column(db.Integer, default=lambda: datetime.now().year)
    createddate = db.Column(db.DateTime, default=datetime.now)
    lastupdateddate = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))