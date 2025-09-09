from datetime import datetime, timezone

# Import db from user model
from models import db


class EligibilityVerification(db.Model):
    __tablename__ = "eligibility_verification"

    verificationid = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey("tenants.tenant_id"))
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.patient_id"))
    practiceid = db.Column(db.Integer, db.ForeignKey("practice.practiceid"))
    summaryfirstname = db.Column(db.String(100))
    summarylastname = db.Column(db.String(100))
    summarydob = db.Column(db.Date)
    summarycarrier = db.Column(db.String(255))
    summarydeductible = db.Column(db.Numeric(10, 2))
    verificationstatus = db.Column(db.String(50))
    currentstatus = db.Column(db.String(50), default="New")
    assignedto = db.Column(db.Integer)
    assignedby = db.Column(db.Integer)
    assigneddate = db.Column(db.DateTime(timezone=True))
    # ADD THIS MISSING FIELD:
    currentowner = db.Column(db.Integer, db.ForeignKey("employees.emp_id"))
    # ADD THESE FIELDS FROM YOUR DATABASE:
    verificationlabel = db.Column(db.Integer, nullable=False)
    sourcetype = db.Column(db.String(50))
    sourcefile = db.Column(db.String(255))
    insuranceproviderid = db.Column(
        db.Integer, db.ForeignKey("insurance_providers.insuranceproviderid")
    )
    createddate = db.Column(
        db.DateTime(timezone=True), default=datetime.now(timezone.utc)
    )
    lastupdateddate = db.Column(
        db.DateTime(timezone=True),
        default=datetime.now(timezone.utc),
        onupdate=datetime.now(timezone.utc),
    )
    createdby = db.Column(db.Integer, db.ForeignKey("users.user_id"))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey("users.user_id"))
