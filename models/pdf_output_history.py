from models import db
from datetime import datetime, timezone

class PdfOutputHistory(db.Model):
    __tablename__ = 'pdf_output_history'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    tenantid = db.Column(db.Integer, nullable=False)
    practiceid = db.Column(db.Integer, nullable=False)
    patient_id = db.Column(db.Integer, nullable=True)
    templateid = db.Column(db.Integer, nullable=False)
    pdffile = db.Column(db.LargeBinary, nullable=False)
    filename = db.Column(db.String(255), nullable=True)
    action_type = db.Column(db.String(50), nullable=False)  # 'generated', 'regenerated', 'downloaded'
    action_by = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default='active', nullable=False)  # 'active', 'inactive'
    pdf_output_id = db.Column(db.Integer, nullable=False)  # Reference to pdf_output.pdfid
    
    # Standard audit fields
    createddate = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), 
                               onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    createdby = db.Column(db.Integer, nullable=False)
    lastmodifiedby = db.Column(db.Integer, nullable=False)
    
    # Check constraint for action types
    __table_args__ = (
        db.CheckConstraint("action_type IN ('generated', 'regenerated', 'downloaded')",
                          name='pdf_output_history_action_type_check'),
        db.CheckConstraint("status IN ('active', 'inactive')",
                          name='pdf_output_history_status_check'),
    )

    def __repr__(self):
        return f'<PdfOutputHistory {self.id}: {self.filename} - {self.action_type}>'