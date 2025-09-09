from models import db
from datetime import datetime, timezone

class PdfOutput(db.Model):
    __tablename__ = 'pdf_output'
    
    pdfid = db.Column(db.Integer, primary_key=True, autoincrement=True)
    tenantid = db.Column(db.Integer, nullable=False)  # Remove FK constraint for now
    verificationid = db.Column(db.Integer, nullable=False)  # Remove FK constraint for now
    practiceid = db.Column(db.Integer, nullable=False)  # Remove FK constraint for now
    patient_id = db.Column(db.Integer, nullable=True)
    templateid = db.Column(db.Integer, nullable=False)  # Remove FK constraint for now
    pdffile = db.Column(db.LargeBinary, nullable=False)  # Binary PDF data
    generateddate = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    generatedby = db.Column(db.Integer, nullable=False)  # Remove FK constraint for now
    filename = db.Column(db.String(255), nullable=True)
    fieldsreplaced = db.Column(db.Integer, default=0, nullable=True)
    status = db.Column(db.String(50), default='completed', nullable=True)
    
    # Remove all relationships for now to avoid FK issues
    # You can add them back later once you confirm the table structures

    def __repr__(self):
        return f'<PdfOutput {self.pdfid}: {self.filename}>'