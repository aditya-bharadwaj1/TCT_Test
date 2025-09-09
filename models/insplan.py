from datetime import datetime, timezone

# Import db from user model
from models.user import db

class InsPlan(db.Model):
    __tablename__ = 'insplan'

    plannum = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenant.tenantid'))
    insuranceproviderid = db.Column(db.Integer, db.ForeignKey('insurance_providers.insuranceproviderid'))
    groupnum = db.Column(db.String(50))
    plantype = db.Column(db.String(50))
    planname = db.Column(db.String(255))
    carriername = db.Column(db.String(255))
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))


