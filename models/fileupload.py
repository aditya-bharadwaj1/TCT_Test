from datetime import datetime, timezone

# Import db from user model
from models.user import db

class FileUpload(db.Model):
    __tablename__ = 'fileupload'

    fileuploadid = db.Column(db.Integer, primary_key=True)
    uploadfilename = db.Column(db.String(100))
    uploadfiletype = db.Column(db.String(50), default='pdf')
    filerecordtype = db.Column(db.String(50), default='fax')
    filelocation = db.Column(db.String(100))
    iv_insplan = db.Column(db.Integer, db.ForeignKey('eligibility_verification_insplan.iv_insplan_id'))  # ForeignKey can be added if referencing another table
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))
    practiceid = db.Column(db.Integer, db.ForeignKey('practice.practiceid'))
    # patientnum = db.Column(db.Integer, db.ForeignKey('patient.patientnum'))
    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))