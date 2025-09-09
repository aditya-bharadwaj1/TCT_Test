from datetime import datetime, timezone
from models.tenant import Tenant
# Import db from user model
from models.user import db


class EligibilityVerificationInsPlan(db.Model):
    __tablename__ = 'eligibility_verification_insplan'

    iv_insplan_id = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'))
    verificationid = db.Column(db.Integer, db.ForeignKey('eligibility_verification.verificationid'))
    plannum = db.Column(db.Integer, db.ForeignKey('insplan.plannum'))
    verificationdate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    verificationstatus = db.Column(db.String(50), default='Pending')
    isactive = db.Column(db.Boolean, default=True)
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))