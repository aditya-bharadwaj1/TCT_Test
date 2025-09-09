#!/usr/bin/env python3
"""
Backend Requirements Document Generator
Generates a comprehensive PDF requirements document for the Flask backend system.
"""

import os
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from datetime import datetime

def generate_requirements_pdf():
    """Generate comprehensive requirements document for the Flask backend."""
    
    # Create PDF document
    filename = f"Flask_Backend_Requirements_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    doc = SimpleDocTemplate(filename, pagesize=A4)
    story = []
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        alignment=1,  # Center
        textColor=colors.darkblue
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=16,
        spaceAfter=12,
        spaceBefore=20,
        textColor=colors.darkblue
    )
    
    subheading_style = ParagraphStyle(
        'CustomSubHeading',
        parent=styles['Heading3'],
        fontSize=14,
        spaceAfter=8,
        spaceBefore=12,
        textColor=colors.darkgreen
    )
    
    # Title Page
    story.append(Paragraph("Flask Backend System", title_style))
    story.append(Paragraph("Requirements Document", title_style))
    story.append(Spacer(1, 0.5*inch))
    story.append(Paragraph("Dental Insurance Verification Application", styles['Title']))
    story.append(Spacer(1, 0.3*inch))
    story.append(Paragraph(f"Generated on: {datetime.now().strftime('%B %d, %Y')}", styles['Normal']))
    story.append(Paragraph("Version: 1.0", styles['Normal']))
    story.append(PageBreak())
    
    # Table of Contents
    story.append(Paragraph("Table of Contents", heading_style))
    toc_data = [
        ["1.", "System Overview", "3"],
        ["2.", "Architecture Overview", "4"],
        ["3.", "Functional Requirements", "5"],
        ["4.", "Database Schema", "8"],
        ["5.", "API Endpoints", "10"],
        ["6.", "Security Requirements", "12"],
        ["7.", "Technology Stack", "13"],
        ["8.", "Deployment Requirements", "14"],
        ["9.", "Integration Requirements", "15"],
        ["10.", "Performance Requirements", "16"]
    ]
    
    toc_table = Table(toc_data, colWidths=[0.5*inch, 4*inch, 1*inch])
    toc_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
    ]))
    story.append(toc_table)
    story.append(PageBreak())
    
    # 1. System Overview
    story.append(Paragraph("1. System Overview", heading_style))
    
    story.append(Paragraph("1.1 Project Description", subheading_style))
    overview_text = """
    The Flask Backend System is a comprehensive RESTful API service designed for dental insurance verification processing. 
    It serves as the core business logic layer for a full-stack dental insurance verification application, providing 
    secure, scalable, and efficient data processing capabilities for dental practices, insurance providers, and 
    administrative personnel.
    """
    story.append(Paragraph(overview_text, styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("1.2 Key Features", subheading_style))
    features = [
        "Multi-tenant architecture supporting multiple dental practices",
        "Role-based access control (RBAC) with granular permissions",
        "Comprehensive insurance eligibility verification workflow",
        "Automated PDF generation and scheduling system",
        "AI-powered document processing using Google Gemini AI",
        "Extensive audit logging and activity tracking",
        "Spreadsheet data processing and import capabilities",
        "Real-time assignment and routing system",
        "RESTful API with JWT-based authentication"
    ]
    
    for feature in features:
        story.append(Paragraph(f"• {feature}", styles['Normal']))
    story.append(PageBreak())
    
    # 2. Architecture Overview
    story.append(Paragraph("2. Architecture Overview", heading_style))
    
    story.append(Paragraph("2.1 System Architecture", subheading_style))
    arch_text = """
    The system follows a layered service-oriented architecture pattern with clear separation of concerns:
    
    • <b>Presentation Layer:</b> RESTful API endpoints (app.py)
    • <b>Business Logic Layer:</b> Service classes handling core business operations
    • <b>Data Access Layer:</b> DAO (Data Access Objects) for database operations
    • <b>Data Layer:</b> SQLAlchemy ORM models and PostgreSQL database
    • <b>Infrastructure Layer:</b> Configuration, logging, and utility functions
    """
    story.append(Paragraph(arch_text, styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("2.2 Core Components", subheading_style))
    
    # Components table
    components_data = [
        ["Component", "Description", "Files"],
        ["Main Application", "Flask app with route definitions", "app.py (~5000+ lines)"],
        ["Models", "SQLAlchemy ORM models (40+ models)", "models/*.py"],
        ["Services", "Business logic layer", "services/*.py"],
        ["DAOs", "Data access objects", "dao/*.py"],
        ["Utilities", "Auth middleware & helpers", "utils/*.py"],
        ["Configuration", "YAML-based config management", "config/*.py"]
    ]
    
    components_table = Table(components_data, colWidths=[1.5*inch, 2.5*inch, 2*inch])
    components_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    story.append(components_table)
    story.append(PageBreak())
    
    # 3. Functional Requirements
    story.append(Paragraph("3. Functional Requirements", heading_style))
    
    story.append(Paragraph("3.1 User Management", subheading_style))
    user_reqs = [
        "User registration and authentication with JWT tokens",
        "Role-based access control (Admin, Shift Executive/Lead, Quality Control)",
        "Password hashing using bcrypt",
        "User profile management and status tracking",
        "Session management with token refresh capabilities"
    ]
    for req in user_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("3.2 Practice Management", subheading_style))
    practice_reqs = [
        "Multi-tenant practice registration and management",
        "Practice profile with contact information and settings",
        "PMS (Practice Management System) integration support",
        "Practice-specific configuration and customization",
        "Insurance provider associations per practice"
    ]
    for req in practice_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("3.3 Eligibility Verification System", subheading_style))
    verification_reqs = [
        "Comprehensive eligibility verification workflow",
        "Patient demographic and insurance information management",
        "Dynamic verification forms with field history tracking",
        "Status management (New, In Progress, Completed, etc.)",
        "Assignment and routing capabilities",
        "Verification comments and notes system",
        "Batch processing from spreadsheet uploads"
    ]
    for req in verification_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("3.4 Document Processing", subheading_style))
    doc_reqs = [
        "Automated PDF generation with scheduled processing",
        "AI-powered document analysis using Google Gemini AI",
        "Template-based PDF generation with custom layouts",
        "File upload and processing capabilities",
        "Document version control and history tracking"
    ]
    for req in doc_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("3.5 Data Processing", subheading_style))
    data_reqs = [
        "Excel/CSV spreadsheet import and processing",
        "Data validation and transformation",
        "Bulk operations support",
        "Error handling and reporting for data imports",
        "Progress tracking for long-running operations"
    ]
    for req in data_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(PageBreak())
    
    # 4. Database Schema
    story.append(Paragraph("4. Database Schema", heading_style))
    
    story.append(Paragraph("4.1 Core Entities", subheading_style))
    
    # Database entities table
    entities_data = [
        ["Entity", "Description", "Key Relationships"],
        ["User", "System users with authentication", "Role, Tenant"],
        ["Practice", "Dental practices (tenants)", "Users, Patients, Insurance"],
        ["Patient", "Patient demographic data", "Practice, Insurance Plans"],
        ["EligibilityVerification", "Verification requests and results", "Patient, Practice, Employee"],
        ["Employee", "Staff members handling verifications", "Practice, Assignments"],
        ["InsuranceProvider", "Insurance company information", "Practice, Patients"],
        ["Role", "User roles and permissions", "Users"],
        ["ActivityLog", "Audit trail for all operations", "Users, All Entities"],
        ["PDFOutput", "Generated documents and reports", "Verification, Practice"],
        ["FileUpload", "Uploaded files and processing status", "Practice, User"]
    ]
    
    entities_table = Table(entities_data, colWidths=[1.2*inch, 2.3*inch, 2.5*inch])
    entities_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'TOP')
    ]))
    story.append(entities_table)
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("4.2 Database Design Principles", subheading_style))
    db_principles = [
        "Multi-tenant architecture with tenant isolation",
        "Comprehensive audit logging with change tracking",
        "Foreign key relationships ensuring referential integrity",
        "Timestamp tracking (created/modified dates) on all entities",
        "Soft deletes with status fields where applicable",
        "Normalized design with appropriate indexing strategy"
    ]
    for principle in db_principles:
        story.append(Paragraph(f"• {principle}", styles['Normal']))
    story.append(PageBreak())
    
    # 5. API Endpoints
    story.append(Paragraph("5. API Endpoints", heading_style))
    
    story.append(Paragraph("5.1 Authentication Endpoints", subheading_style))
    auth_endpoints = [
        ["POST", "/api/register", "User registration"],
        ["POST", "/api/login", "User authentication"],
        ["GET", "/api/dashboard", "User dashboard (protected)"]
    ]
    
    auth_table = Table([["Method", "Endpoint", "Description"]] + auth_endpoints, colWidths=[1*inch, 2*inch, 3*inch])
    auth_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    story.append(auth_table)
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("5.2 Practice Management Endpoints", subheading_style))
    practice_endpoints = [
        ["GET", "/api/practices", "List all practices"],
        ["POST", "/api/practices", "Create new practice"],
        ["GET", "/api/practices/{id}", "Get practice details"],
        ["PUT", "/api/practices/{id}", "Update practice"],
        ["DELETE", "/api/practices/{id}", "Delete practice"]
    ]
    
    practice_table = Table([["Method", "Endpoint", "Description"]] + practice_endpoints, colWidths=[1*inch, 2*inch, 3*inch])
    practice_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightgreen),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    story.append(practice_table)
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("5.3 Eligibility Verification Endpoints", subheading_style))
    verification_endpoints = [
        ["GET", "/api/verifications", "List verifications (role-based)"],
        ["POST", "/api/verifications", "Create verification"],
        ["GET", "/api/verifications/{id}", "Get verification details"],
        ["PUT", "/api/verifications/{id}", "Update verification"],
        ["POST", "/api/verifications/assign", "Assign verification"],
        ["POST", "/api/verifications/bulk", "Bulk operations"]
    ]
    
    verification_table = Table([["Method", "Endpoint", "Description"]] + verification_endpoints, colWidths=[1*inch, 2*inch, 3*inch])
    verification_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightyellow),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    story.append(verification_table)
    story.append(PageBreak())
    
    # 6. Security Requirements
    story.append(Paragraph("6. Security Requirements", heading_style))
    
    story.append(Paragraph("6.1 Authentication & Authorization", subheading_style))
    security_reqs = [
        "JWT (JSON Web Token) based authentication with 24-hour expiry",
        "Password hashing using bcrypt with salt",
        "Role-based access control with granular permissions",
        "Token validation middleware for protected endpoints",
        "Session management with automatic token refresh"
    ]
    for req in security_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("6.2 Data Protection", subheading_style))
    data_protection = [
        "HIPAA compliance for patient data handling",
        "Multi-tenant data isolation",
        "Input validation and sanitization",
        "SQL injection prevention through ORM",
        "Comprehensive audit logging of all data access and modifications",
        "Secure file upload with validation and scanning"
    ]
    for req in data_protection:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("6.3 Communication Security", subheading_style))
    comm_security = [
        "HTTPS enforcement for all API communications",
        "CORS configuration for cross-origin requests",
        "API rate limiting and request throttling",
        "Input validation for all request parameters",
        "Secure error handling without information leakage"
    ]
    for req in comm_security:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(PageBreak())
    
    # 7. Technology Stack
    story.append(Paragraph("7. Technology Stack", heading_style))
    
    # Technology stack table
    tech_data = [
        ["Category", "Technology", "Version", "Purpose"],
        ["Framework", "Flask", "3.1.1", "Web application framework"],
        ["Database", "PostgreSQL", "Latest", "Primary data storage"],
        ["ORM", "SQLAlchemy", "2.0.41", "Database abstraction layer"],
        ["Authentication", "PyJWT", "2.10.1", "JSON Web Token handling"],
        ["Password Hashing", "bcrypt", "4.3.0", "Secure password storage"],
        ["PDF Generation", "ReportLab", "4.4.3", "PDF document creation"],
        ["PDF Processing", "PyMuPDF", "1.24.5", "PDF manipulation"],
        ["Data Processing", "Pandas", "2.2.3", "Data analysis and processing"],
        ["Excel Processing", "openpyxl", "3.1.5", "Excel file handling"],
        ["AI Integration", "google-generativeai", "0.8.5", "Google Gemini AI"],
        ["Scheduling", "APScheduler", "3.11.0", "Background task scheduling"],
        ["Configuration", "PyYAML", "6.0.2", "YAML configuration files"],
        ["HTTP Client", "requests", "2.32.3", "External API communication"],
        ["Web Scraping", "beautifulsoup4", "4.13.4", "HTML parsing"],
        ["Environment", "python-dotenv", "1.1.1", "Environment variable management"]
    ]
    
    tech_table = Table(tech_data, colWidths=[1*inch, 1.5*inch, 1*inch, 2.5*inch])
    tech_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.darkblue),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.lightblue),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    story.append(tech_table)
    story.append(PageBreak())
    
    # 8. Deployment Requirements
    story.append(Paragraph("8. Deployment Requirements", heading_style))
    
    story.append(Paragraph("8.1 System Requirements", subheading_style))
    system_reqs = [
        "Python 3.8+ runtime environment",
        "PostgreSQL database server (version 12+)",
        "Minimum 2GB RAM for development, 4GB+ for production",
        "50GB+ disk space for application and data storage",
        "Network connectivity for external API integrations (Google AI, etc.)"
    ]
    for req in system_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("8.2 Configuration Requirements", subheading_style))
    config_reqs = [
        "YAML-based configuration files for environment settings",
        "Environment variables for sensitive configuration (database credentials, API keys)",
        "Logging configuration with file rotation and retention policies",
        "SSL/TLS certificate configuration for HTTPS",
        "CORS configuration for frontend integration"
    ]
    for req in config_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("8.3 Monitoring & Logging", subheading_style))
    monitoring_reqs = [
        "Comprehensive application logging with configurable levels",
        "Database connection monitoring and health checks",
        "API endpoint performance monitoring",
        "Error tracking and alerting system",
        "Activity log retention and archival policies"
    ]
    for req in monitoring_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(PageBreak())
    
    # 9. Integration Requirements
    story.append(Paragraph("9. Integration Requirements", heading_style))
    
    story.append(Paragraph("9.1 Frontend Integration", subheading_style))
    frontend_reqs = [
        "RESTful API endpoints compatible with React TypeScript frontend",
        "CORS configuration for cross-origin requests from frontend domain",
        "JSON-based request/response format with consistent error handling",
        "Authentication token integration for session management",
        "Role-based data filtering and access control"
    ]
    for req in frontend_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("9.2 External Service Integration", subheading_style))
    external_reqs = [
        "Google Gemini AI API integration for document processing",
        "Email service integration for notifications (Flask-Mail)",
        "File storage integration (local filesystem or cloud storage)",
        "Insurance provider API integrations (future enhancement)",
        "PMS (Practice Management System) integration capabilities"
    ]
    for req in external_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("9.3 Data Integration", subheading_style))
    data_reqs = [
        "Excel/CSV file import with validation and error reporting",
        "Bulk data processing with progress tracking",
        "Data export capabilities (PDF, Excel, CSV formats)",
        "Database backup and restore integration",
        "Data migration tools for system upgrades"
    ]
    for req in data_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(PageBreak())
    
    # 10. Performance Requirements
    story.append(Paragraph("10. Performance Requirements", heading_style))
    
    story.append(Paragraph("10.1 Response Time Requirements", subheading_style))
    performance_reqs = [
        "API endpoint response time: < 2 seconds for standard requests",
        "Database query performance: < 1 second for simple queries",
        "File upload processing: < 30 seconds for typical spreadsheet files",
        "PDF generation: < 10 seconds for standard reports",
        "Authentication: < 1 second for login/token validation"
    ]
    for req in performance_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("10.2 Scalability Requirements", subheading_style))
    scalability_reqs = [
        "Support for 100+ concurrent users per tenant",
        "Handle 10,000+ eligibility verifications per tenant per month",
        "Process spreadsheet files with up to 5,000 records",
        "Database optimization for tables with millions of records",
        "Background task processing with queue management"
    ]
    for req in scalability_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    story.append(Paragraph("10.3 Availability Requirements", subheading_style))
    availability_reqs = [
        "System uptime: 99.5% availability during business hours",
        "Graceful error handling with meaningful error messages",
        "Database connection pooling and retry mechanisms",
        "Background service recovery and restart capabilities",
        "Data backup and disaster recovery procedures"
    ]
    for req in availability_reqs:
        story.append(Paragraph(f"• {req}", styles['Normal']))
    story.append(Spacer(1, 12))
    
    # Footer
    story.append(Spacer(1, 0.5*inch))
    story.append(Paragraph("--- End of Document ---", styles['Normal']))
    story.append(Paragraph(f"Document generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
    
    # Build PDF
    doc.build(story)
    return filename

if __name__ == "__main__":
    try:
        print("Generating Flask Backend Requirements Document...")
        filename = generate_requirements_pdf()
        print(f"Requirements document generated successfully: {filename}")
        print(f"File location: {os.path.abspath(filename)}")
    except Exception as e:
        print(f"Error generating requirements document: {str(e)}")
        import traceback
        traceback.print_exc()