from datetime import datetime, timezone

# Import db from user model
from models import db

class Patient(db.Model):
    __tablename__ = 'patient'

    patient_id = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'))  # assuming there's a tenant table
    lname = db.Column(db.String(100))
    fname = db.Column(db.String(100))
    middlei = db.Column(db.String(10))
    birthdate = db.Column(db.Date)
    address = db.Column(db.String(255))
    city = db.Column(db.String(100))
    state = db.Column(db.String(50))
    zip = db.Column(db.String(20))
    phone = db.Column(db.String(20))
    email = db.Column(db.String(255))
    idnumber = db.Column(db.String(25))
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))  # assuming users table
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))  # assuming users table
    subscriber_name = db.Column(db.String(100))
    subscriber_dob = db.Column(db.Date)
    relationship = db.Column(db.String(50))
    insurance_name = db.Column(db.String(100))
    insurance_tel = db.Column(db.String(20))   