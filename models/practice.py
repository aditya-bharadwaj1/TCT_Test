from datetime import datetime
from models import db


class Practice(db.Model):
    __tablename__ = "practice"

    practiceid = db.Column(db.Integer, primary_key=True)
    tenantid = db.Column(db.Integer, nullable=True)
    practicename = db.Column(db.String(255), unique=True, nullable=False)
    address = db.Column(db.String(255))
    city = db.Column(db.String(100))
    state = db.Column(db.String(50))
    zip = db.Column(db.String(20))
    contactperson = db.Column(db.String(100))
    contactphone = db.Column(db.String(20))
    contactemail = db.Column(db.String(255))
    pmsintegrationdetails = db.Column(db.Text)
    website = db.Column(db.Text)
    status = db.Column(db.String(50), default="Active")
    createddate = db.Column(db.DateTime, default=datetime.utcnow)
    lastupdateddate = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    createdby = db.Column(
        db.Integer, db.ForeignKey("users.user_id")
    )  # assuming users table
    lastmodifiedby = db.Column(
        db.Integer, db.ForeignKey("users.user_id")
    )  # assuming users table
