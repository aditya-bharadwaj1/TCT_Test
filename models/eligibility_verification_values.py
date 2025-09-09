from datetime import datetime, timezone

# Import db from user model
from models.user import db


class EligibilityVerificationValues(db.Model):
    __tablename__ = "eligibility_verification_values"

    verificationvalueid = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, db.ForeignKey("tenants.tenant_id"))
    eligibility_verification_insplanid = db.Column(
        db.Integer, db.ForeignKey("eligibility_verification_insplan.iv_insplan_id")
    )
    practicefieldid = db.Column(
        db.Integer, db.ForeignKey("practice_verification_field.practicefieldid")
    )
    fieldvalue = db.Column(db.Text)
    ismanuallyentered = db.Column(db.Boolean, default=False)
    source = db.Column(db.String(50), default="fax")
    datecaptured = db.Column(
        db.DateTime(timezone=True), default=datetime.now(timezone.utc)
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
    provider_id = db.Column(
        db.Integer,
        db.ForeignKey("insurance_providers.insuranceproviderid"),
        nullable=False,
    )
    batch_log_id = db.Column(db.Integer, db.ForeignKey("batch_log.id"), nullable=True)
    adacodeid = db.Column(
        db.Integer, db.ForeignKey("ada_code_master.adacodeid")
    )  # Assuming FK to ada_code_master
    field_type = db.Column(db.String(50))
    additional_data = db.Column((db.String(5000)))
    coveragepercent = db.Column(db.Numeric)  # Numeric is used for precision decimals
    frequency = db.Column(db.String(25))
    age_limit = db.Column(db.String(30))
    deductable = db.Column(db.String(30))
    history = db.Column(db.Date)
    history_text = db.Column(db.String(50))
    provider = db.relationship(
        "InsuranceProvider", backref="eligibility_verification_values"
    )
    batch_log_entry = db.relationship(
        "BatchLog",
        backref="eligibility_verification_values",
        foreign_keys=[batch_log_id],
    )
