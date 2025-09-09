from datetime import datetime, timezone
from models import db

class UserAssignment(db.Model):
    __tablename__ = 'eligibility_verification_userassignments'
    
    assignmentid = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, nullable=False)
    assignedto = db.Column(db.Integer, db.ForeignKey('employees.emp_id'), nullable=False)
    assignedby = db.Column(db.Integer, db.ForeignKey('employees.emp_id'), nullable=False)
    verificationid = db.Column(db.Integer, db.ForeignKey('eligibility_verification.verificationid'), nullable=False)
    previousassignedto = db.Column(db.Integer, db.ForeignKey('employees.emp_id'), nullable=True)
    assignmentdate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    
    # Maintenance fields
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    
    # Relationships
    assigned_to_employee = db.relationship('Employee', foreign_keys=[assignedto])
    assigned_by_employee = db.relationship('Employee', foreign_keys=[assignedby])
    previous_assigned_employee = db.relationship('Employee', foreign_keys=[previousassignedto])
    verification = db.relationship('EligibilityVerification', foreign_keys=[verificationid])
