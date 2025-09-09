from datetime import datetime, timezone
from models import db


class PracticeInsuranceAssociation(db.Model):
    """
    Represents the practice_insurance_associations table in the database.
    Links practices with insurance providers and defines network status.
    """

    __tablename__ = "practice_insurance_associations"

    # Primary key with SERIAL (auto-increment)
    associationid = db.Column(db.Integer, primary_key=True)

    # Foreign key references
    practiceid = db.Column(
        db.Integer, db.ForeignKey("practice.practiceid"), nullable=False
    )
    insuranceproviderid = db.Column(
        db.Integer,
        db.ForeignKey("insurance_providers.insuranceproviderid"),
        nullable=False,
    )

    # Network status for QC rules
    networkstatus = db.Column(db.String(20), nullable=False)

    # Contract effective date
    effectivedate = db.Column(db.Date, nullable=True)

    # Status flag
    isactive = db.Column(db.Boolean, default=True)

    # Audit trail timestamps
    createddate = db.Column(
        db.DateTime(timezone=True), default=datetime.now(timezone.utc)
    )
    lastupdateddate = db.Column(
        db.DateTime(timezone=True),
        default=datetime.now(timezone.utc),
        onupdate=datetime.now(timezone.utc),
    )

    # User audit references
    createdby = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=True)
    lastmodifiedby = db.Column(
        db.Integer, db.ForeignKey("users.user_id"), nullable=True
    )

    # Tenant isolation
    tenantid = db.Column(db.Integer, db.ForeignKey("tenants.tenant_id"), nullable=True)

    # Relationships
    practice = db.relationship("Practice", backref="insurance_associations")
    insurance_provider = db.relationship(
        "InsuranceProvider", backref="practice_associations"
    )
    created_by_user = db.relationship(
        "User",
        foreign_keys=[createdby],
        backref="created_practice_insurance_associations",
    )
    modified_by_user = db.relationship(
        "User",
        foreign_keys=[lastmodifiedby],
        backref="modified_practice_insurance_associations",
    )
    tenant = db.relationship("Tenant", backref="practice_insurance_associations")

    # Table constraints
    __table_args__ = (
        db.UniqueConstraint(
            "practiceid",
            "insuranceproviderid",
            "tenantid",
            name="unique_practice_insurance_tenant",
        ),
        db.Index("idx_practice_insurance_active", "practiceid", "isactive"),
        db.Index("idx_insurance_practice_active", "insuranceproviderid", "isactive"),
        db.Index("idx_tenant_associations", "tenantid", "isactive"),
    )

    def __repr__(self):
        return f"<PracticeInsuranceAssociation {self.associationid}: Practice {self.practiceid} - Insurance {self.insuranceproviderid}>"
