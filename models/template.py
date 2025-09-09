from models import db
from datetime import datetime, timezone

class Template(db.Model):
    __tablename__ = 'template'
    
    templateid = db.Column(db.Integer, primary_key=True, autoincrement=True)
    tenantid = db.Column(db.Integer, nullable=False)  # Remove FK constraint for now
    practiceid = db.Column(db.Integer, nullable=False)  # Remove FK constraint for now
    templatename = db.Column(db.String(255), nullable=False)
    fieldcount = db.Column(db.Integer, nullable=True)
    templatestructure = db.Column(db.Text, nullable=True)
    issystemdefault = db.Column(db.Boolean, default=False, nullable=True)
    pdftemplatefile = db.Column(db.LargeBinary, nullable=True)  # Binary PDF data
    createddate = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    lastupdateddate = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), 
                               onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    createdby = db.Column(db.Integer, nullable=True)  # Remove FK constraint for now
    lastmodifiedby = db.Column(db.Integer, nullable=True)  # Remove FK constraint for now
    
    # Remove all relationships for now to avoid FK issues
    # You can add them back later once you confirm the table structures

    def __repr__(self):
        return f'<Template {self.templateid}: {self.templatename}>'