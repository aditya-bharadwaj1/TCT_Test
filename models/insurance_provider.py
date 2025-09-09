
from models import db
from datetime import datetime

class InsuranceProvider(db.Model):
    __tablename__ = 'insurance_providers'

    insuranceproviderid = db.Column(db.Integer, primary_key=True)
    providername = db.Column(db.String(255), nullable=False)
    phonenumber = db.Column(db.String(20))
    email = db.Column(db.String(255))
    website = db.Column(db.String(255))
    address = db.Column(db.Text)
    city = db.Column(db.String(100))
    state = db.Column(db.String(50))
    zip = db.Column(db.String(20))
    isactive = db.Column(db.Boolean, default=True)
    createddate = db.Column(db.DateTime, default=datetime.utcnow)
    lastupdateddate = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))  # Adjust if table name is different
    tenantid = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'))  # assuming there's a tenant table
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))  # Adjust if table name is different