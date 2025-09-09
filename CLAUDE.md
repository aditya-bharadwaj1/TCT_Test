# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a full-stack dental insurance verification application with:
- **Python Flask Backend** (in `/Python/`) - RESTful API with comprehensive business logic
- **React TypeScript Frontend** (in `/frontend/`) - Modern web interface with role-based dashboards

## Development Commands

### Python Backend (in `/Python/` directory)
- `python app.py` - Start Flask development server (debug mode enabled)
- `pip install -r requirements.txt` - Install Python dependencies

### Frontend (in `/frontend/` directory)  
- `npm run dev` - Start development server on http://localhost:8080
- `npm run build` - Build for production
- `npm run build:dev` - Build in development mode
- `npm run lint` - Run ESLint for code quality checks
- `npm install` - Install all dependencies

## Architecture Overview

### Backend Architecture (Flask)

The Python backend follows a layered service-oriented architecture:

**Core Structure:**
- `app.py` - Main Flask application with all route definitions (~5000+ lines)
- `/models/` - SQLAlchemy ORM models (40+ models for comprehensive data layer)
- `/services/` - Business logic layer with dedicated services for each domain
- `/dao/` - Data access objects for complex database operations
- `/utils/` - Utility functions including authentication middleware
- `/config/` - Configuration management with YAML-based settings

**Key Services:**
- `EligibilityVerificationService` - Core business logic for insurance verification
- `PdfGenerationService` & `PDFSchedulerService` - Automated PDF generation with scheduling
- `SpreadsheetProcessingService` - Excel/CSV data processing
- `AssignmentService` - Work assignment and routing logic
- `ActivityLogService` - Comprehensive audit logging
- `GeminiAiService` - AI integration for document processing

**Database Design:**
- Comprehensive multi-tenant architecture
- Role-based access control with granular permissions
- Complex relationship modeling for practices, patients, and insurance providers
- Activity logging and change tracking throughout

### Frontend Architecture (React + TypeScript)

Built with Vite, React 18, shadcn/ui, and Tailwind CSS following feature-based architecture:

**Key Features:**
- Role-based dashboards for different user types (Admin, Shift Executives/Leads, Quality Control)
- PIE (Pre-Insurance Estimate) system with comprehensive form management
- Dynamic eligibility verification forms with field history tracking
- Practice and patient management with insurance provider associations

**Technology Stack:**
- React Query (TanStack) for server state management
- React Hook Form with Zod validation
- shadcn/ui components built on Radix UI primitives
- Framer Motion for animations

### Integration Points

**Authentication Flow:**
- JWT token-based authentication with automatic refresh
- Role-based route protection and dashboard routing
- Session management across both frontend and backend

**Data Flow:**
- Frontend uses React Query for API state management
- Backend provides comprehensive REST API with role-based data filtering
- Real-time updates through polling mechanisms for status changes

## Important Development Notes

### Backend Specific
- **Database Initialization**: Tables are auto-created on startup via SQLAlchemy
- **Multi-tenant Support**: All models include tenant isolation
- **Logging**: Comprehensive logging system with file-based output
- **PDF Generation**: Scheduled background processing for document generation
- **AI Integration**: Google Gemini AI for document analysis and processing

### Frontend Specific  
- **No Test Framework**: Currently no testing setup configured
- **Relaxed TypeScript**: Uses relaxed TS settings for rapid development
- **Path Aliases**: `@/*` resolves to `./src/*`
- **Port Configuration**: Development server runs on port 8080

### Development Workflow
- Backend runs independently on Flask development server
- Frontend connects to backend API for all data operations
- Both applications support hot reloading during development
- Role-based access control must be considered for all new features