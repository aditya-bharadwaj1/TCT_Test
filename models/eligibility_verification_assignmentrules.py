from datetime import datetime, timezone
from models import db

class EligibilityVerificationAssignmentRules(db.Model):
    __tablename__ = 'eligibility_verification_assignmentrules'

    ruleid = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey('tenants.tenant_id'))
    rulename = db.Column(db.String(100))
    description = db.Column(db.String(255))
    condition = db.Column(db.String(255))
    assignedto = db.Column(db.Integer, db.ForeignKey('employees.emp_id'))
    practiceid = db.Column(db.Integer, db.ForeignKey('practice.practiceid'))
    issystemdefault = db.Column(db.Boolean, default=False)
    isactive = db.Column(db.Boolean, default=True)
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))