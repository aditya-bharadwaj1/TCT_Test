from datetime import datetime
import time
import google.generativeai as genai
from google.generativeai.types import HarmCategory, HarmBlockThreshold
import json
import os
import re
import json
import logging
from config.config_loader import load_config

logger = logging.getLogger(__name__)


class GeminiAIService:
    """Enhanced Gemini AI service with input type support"""

    def __init__(self):
        """Initialize Gemini AI service with input type configuration"""
        logger.info("Initializing Enhanced GeminiAIService with Input Type Support")
        self.config = load_config()

        # Configure Gemini AI
        genai.configure(api_key=self.config["API"]["GEMINI_API"])
        self.model = genai.GenerativeModel(
            self.config["PDF_PROCESSING"]["GEMINI"]["MODEL"]
        )

        # Using a seperate gemini model for call recording analysis
        self.call_recording_model = genai.GenerativeModel(
            self.config["GEMINI_MODELS"]["CALL_RECORDING_MODEL"]
        )

        # Get enabled providers, input types, and mismatch handling
        self.enabled_providers = self.config["PDF_PROCESSING"]["ENABLED_PROVIDERS"]
        self.enabled_input_types = self.config["PDF_PROCESSING"]["ENABLED_INPUT_TYPES"]
        self.mismatch_handling = self.config["PDF_PROCESSING"]["MISMATCH_HANDLING"]

        # Safety settings - Disabled for medical/dental insurance processing
        # Only use officially supported categories
        self.safety_settings = {
            HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
            HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
            HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
            HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
        }

        # Add civic integrity if it exists (newer API versions)
        try:
            if hasattr(HarmCategory, "HARM_CATEGORY_CIVIC_INTEGRITY"):
                self.safety_settings[HarmCategory.HARM_CATEGORY_CIVIC_INTEGRITY] = (
                    HarmBlockThreshold.BLOCK_NONE
                )
        except:
            pass

        # Rate limiting settings for API calls
        self.last_api_call = None
        self.min_delay_seconds = 2  # 2 seconds between API calls

        logger.info(
            f"Enhanced GeminiAIService initialized for input types: {self.enabled_input_types}"
        )
        logger.info(f"Enabled providers: {self.enabled_providers}")

    def extract_provider_data(self, file_path, expected_provider, input_type):
        """
        Extract data using provider and input type specific prompt with validation

        Args:
            file_path (str): Path to PDF/FAX file
            expected_provider (str): Expected provider (cigna, delta_dental, metlife)
            input_type (str): Input type (pdf, fax)

        Returns:
            dict: Complete extraction results with provider validation
        """
        try:
            filename = os.path.basename(file_path)
            logger.info(f"Processing {input_type}/{expected_provider} file: {filename}")

            # Validate file exists
            if not os.path.exists(file_path):
                return self._create_error_response(
                    f"File not found: {file_path}", expected_provider, input_type
                )

            # Get provider and input type specific prompt
            prompt = self._get_provider_input_type_prompt(expected_provider, input_type)
            if not prompt:
                return self._create_error_response(
                    f"No prompt configured for {input_type}/{expected_provider}",
                    expected_provider,
                    input_type,
                )

            # Read PDF/FAX file
            with open(file_path, "rb") as file:
                file_data = file.read()

            # Create file part for Gemini (supports both PDF and images for FAX)
            file_part = {"mime_type": "application/pdf", "data": file_data}

            logger.info(
                f"Sending to Gemini with {input_type}/{expected_provider} prompt..."
            )

            # Generate content using provider and input type specific prompt
            response = self.model.generate_content(
                [prompt, file_part], safety_settings=self.safety_settings
            )

            if not response.text:
                return self._create_error_response(
                    "No response from Gemini AI", expected_provider, input_type
                )

            # Parse and validate response
            parsed_result = self._parse_and_validate_response(
                response.text, expected_provider, input_type
            )

            if parsed_result["success"]:
                # Check for provider mismatch
                provider_verification = parsed_result.get("provider_verification", {})
                detected_provider = provider_verification.get("detected_provider")
                is_correct_provider = provider_verification.get(
                    "is_correct_provider", True
                )

                if not is_correct_provider:
                    # Handle provider mismatch
                    return self._handle_provider_mismatch(
                        expected_provider,
                        detected_provider,
                        input_type,
                        parsed_result,
                        response.text,
                        filename,
                    )

                logger.info(
                    f" Successfully processed {input_type}/{expected_provider} file: {filename}"
                )
                logger.info(f"Confidence: {parsed_result['confidence_score']}")

                return {
                    "success": True,
                    "provider": expected_provider,
                    "input_type": input_type,
                    "detected_provider": detected_provider,
                    "provider_match": True,
                    "confidence_score": parsed_result["confidence_score"],
                    "document_type": parsed_result.get("document_type", "unknown"),
                    "extracted_data": parsed_result["extracted_data"],
                    "provider_verification": provider_verification,
                    "raw_response": response.text,
                }
            else:
                logger.error(
                    f" Failed to parse {input_type}/{expected_provider} response: {parsed_result['error']}"
                )
                return self._create_error_response(
                    parsed_result["error"], expected_provider, input_type, response.text
                )

        except Exception as e:
            logger.error(
                f" Error processing {input_type}/{expected_provider} file: {str(e)}"
            )
            return self._create_error_response(
                f"Processing error: {str(e)}", expected_provider, input_type
            )

    def _get_provider_input_type_prompt(self, provider, input_type):
        """Get provider and input type specific prompt from configuration"""
        try:
            # Enhanced prompt mapping with input type support
            prompt_mapping = {
                ("cigna", "pdf"): "CIGNA_PDF",
                ("cigna", "fax"): "CIGNA_FAX",
                ("delta_dental", "pdf"): "DELTA_DENTAL_PDF",
                ("delta_dental", "fax"): "DELTA_DENTAL_FAX",
                ("metlife", "pdf"): "METLIFE_PDF",
                ("metlife", "fax"): "METLIFE_FAX",
            }

            prompt_key = prompt_mapping.get((provider.lower(), input_type.lower()))
            if not prompt_key:
                logger.error(f"No prompt mapping found for {input_type}/{provider}")
                return None

            prompt = self.config["PROMPTS"].get(prompt_key)
            if not prompt:
                logger.error(f"No prompt found for key: {prompt_key}")
                return None

            logger.debug(f"Using prompt: {prompt_key} for {input_type}/{provider}")
            return prompt

        except Exception as e:
            logger.error(f"Error getting prompt for {input_type}/{provider}: {str(e)}")
            return None

    def _parse_and_validate_response(
        self, response_text, expected_provider, input_type
    ):
        """Parse and validate provider and input type specific response"""
        try:
            # Clean response text
            json_text = response_text.strip()
            if json_text.startswith("```json"):
                json_text = json_text.replace("```json", "").replace("```", "").strip()
            elif json_text.startswith("```"):
                json_text = json_text.replace("```", "").strip()

            # Parse JSON
            parsed_data = json.loads(json_text)

            # Auto-add provider verification if missing
            if "provider_verification" not in parsed_data:
                parsed_data["provider_verification"] = {
                    "expected_provider": expected_provider,
                    "detected_provider": expected_provider,
                    "is_correct_provider": True,
                    "input_type": input_type,
                }
                logger.info(
                    f"Auto-added missing provider verification for {input_type}/{expected_provider}"
                )

            # Validate required fields
            required_fields = [
                "provider_verification",
                "confidence_score",
                "extracted_data",
            ]
            missing_fields = [
                field for field in required_fields if field not in parsed_data
            ]

            if missing_fields:
                return {
                    "success": False,
                    "error": f'Missing required fields: {", ".join(missing_fields)}',
                }

            # Validate and fix confidence score
            try:
                confidence = float(parsed_data["confidence_score"])
                if not (0.0 <= confidence <= 1.0):
                    parsed_data["confidence_score"] = 0.8
            except (ValueError, TypeError):
                parsed_data["confidence_score"] = 0.8

            # Ensure provider verification has expected provider and input type
            verification = parsed_data["provider_verification"]
            if verification.get("expected_provider") != expected_provider:
                verification["expected_provider"] = expected_provider
            if verification.get("input_type") != input_type:
                verification["input_type"] = input_type

            logger.info(" Provider response parsed and validated successfully")
            return {
                "success": True,
                "provider_verification": verification,
                "confidence_score": parsed_data["confidence_score"],
                "document_type": parsed_data.get("document_type", "unknown"),
                "extracted_data": parsed_data.get("extracted_data", {}),
            }

        except json.JSONDecodeError as e:
            logger.error(f"JSON parsing error: {str(e)}")
            return {"success": False, "error": f"JSON parsing error: {str(e)}"}
        except Exception as e:
            logger.error(f"Validation error: {str(e)}")
            return {"success": False, "error": f"Validation error: {str(e)}"}

    def _handle_provider_mismatch(
        self,
        expected_provider,
        detected_provider,
        input_type,
        parsed_result,
        raw_response,
        filename,
    ):
        """Handle provider mismatch based on configuration"""
        logger.warning(f"Provider mismatch detected for {input_type} file {filename}:")
        logger.warning(f"  Expected: {expected_provider}")
        logger.warning(f"  Detected: {detected_provider}")
        logger.warning(f"  Input Type: {input_type}")
        logger.warning(f"  Handling: {self.mismatch_handling}")

        if self.mismatch_handling == "process_with_warning":
            # Continue processing but flag the mismatch
            return {
                "success": True,
                "provider": expected_provider,
                "input_type": input_type,
                "detected_provider": detected_provider,
                "provider_match": False,
                "provider_mismatch": True,
                "confidence_score": parsed_result.get("confidence_score", 0.5),
                "document_type": parsed_result.get("document_type", "mismatch"),
                "extracted_data": parsed_result.get("extracted_data", {}),
                "provider_verification": parsed_result.get("provider_verification", {}),
                "raw_response": raw_response,
                "mismatch_info": {
                    "expected": expected_provider,
                    "detected": detected_provider,
                    "input_type": input_type,
                    "action": "processed_with_warning",
                },
            }

        elif self.mismatch_handling == "manual_review":
            # Flag for manual review
            return {
                "success": False,
                "error": "Provider mismatch - requires manual review",
                "provider": expected_provider,
                "input_type": input_type,
                "detected_provider": detected_provider,
                "provider_match": False,
                "requires_manual_review": True,
                "raw_response": raw_response,
                "mismatch_info": {
                    "expected": expected_provider,
                    "detected": detected_provider,
                    "input_type": input_type,
                    "action": "flagged_for_manual_review",
                },
            }

        elif self.mismatch_handling == "auto_correct":
            # Flag for auto-correction
            return {
                "success": False,
                "error": "Provider mismatch - requires auto-correction",
                "provider": expected_provider,
                "input_type": input_type,
                "detected_provider": detected_provider,
                "provider_match": False,
                "requires_auto_correction": True,
                "raw_response": raw_response,
                "mismatch_info": {
                    "expected": expected_provider,
                    "detected": detected_provider,
                    "input_type": input_type,
                    "action": "requires_auto_correction",
                },
            }

        else:
            # Default: process with warning
            return self._handle_provider_mismatch(
                expected_provider,
                detected_provider,
                input_type,
                parsed_result,
                raw_response,
                filename,
            )

    def _create_error_response(
        self, error_message, expected_provider, input_type, raw_response=None
    ):
        """Create standardized error response with input type support"""
        return {
            "success": False,
            "error": error_message,
            "provider": expected_provider,
            "input_type": input_type,
            "detected_provider": None,
            "provider_match": None,
            "confidence_score": 0.0,
            "extracted_data": None,
            "raw_response": raw_response,
        }

    def test_provider_api_connection(self, provider, input_type):
        """Test API connection with provider and input type specific prompt"""
        try:
            logger.info(f"Testing Gemini API connection for {input_type}/{provider}...")

            # Get provider and input type prompt
            prompt = self._get_provider_input_type_prompt(provider, input_type)
            if not prompt:
                return {
                    "success": False,
                    "error": f"No prompt configured for {input_type}/{provider}",
                }

            # Simple test
            test_prompt = f"Test for {input_type}/{provider}: Return only {{'test': 'success', 'provider': '{provider}', 'input_type': '{input_type}'}}"

            response = self.model.generate_content(
                test_prompt, safety_settings=self.safety_settings
            )

            if response.text:
                logger.info(f" {input_type}/{provider} API connection successful")
                return {
                    "success": True,
                    "message": f"{input_type}/{provider} API connection successful",
                    "provider": provider,
                    "input_type": input_type,
                }
            else:
                logger.error(
                    f" {input_type}/{provider} API connection failed - no response"
                )
                return {
                    "success": False,
                    "error": f"{input_type}/{provider} API connection failed - no response",
                }

        except Exception as e:
            logger.error(f" {input_type}/{provider} API test failed: {str(e)}")
            return {
                "success": False,
                "error": f"{input_type}/{provider} API test failed: {str(e)}",
            }

    def test_all_combinations(self):
        """Test API connections for all enabled input type and provider combinations"""
        test_results = []

        for input_type in self.enabled_input_types:
            for provider in self.enabled_providers:
                result = self.test_provider_api_connection(provider, input_type)
                test_results.append(result)

        return test_results

    def get_available_prompts(self):
        """Get list of available prompts for input type and provider combinations"""
        available_prompts = {}

        for input_type in self.enabled_input_types:
            available_prompts[input_type] = {}

            for provider in self.enabled_providers:
                prompt_key = f"{provider.upper()}_{input_type.upper()}"
                prompt_exists = prompt_key in self.config["PROMPTS"]

                available_prompts[input_type][provider] = {
                    "prompt_key": prompt_key,
                    "available": prompt_exists,
                    "prompt_length": (
                        len(self.config["PROMPTS"].get(prompt_key, ""))
                        if prompt_exists
                        else 0
                    ),
                }

        return available_prompts

    def validate_configuration(self):
        """Validate that all required prompts exist for enabled combinations"""
        validation_results = {
            "valid": True,
            "missing_prompts": [],
            "available_combinations": [],
            "total_combinations": 0,
            "valid_combinations": 0,
        }

        for input_type in self.enabled_input_types:
            for provider in self.enabled_providers:
                combination = f"{input_type}/{provider}"
                validation_results["total_combinations"] += 1

                prompt = self._get_provider_input_type_prompt(provider, input_type)
                if prompt:
                    validation_results["available_combinations"].append(combination)
                    validation_results["valid_combinations"] += 1
                else:
                    validation_results["missing_prompts"].append(combination)
                    validation_results["valid"] = False

        return validation_results

    def analyze_call_transcript(
        self, transcript_text: str, base_name: str, output_folder: str = None
    ):
        """
        Analyze call transcript using Gemini API with call-specific prompt and rate limiting

        Args:
            transcript_text: The transcribed audio text
            base_name: Base filename for reference
            output_folder: Optional folder path to save debug files

        Returns:
            Dict: Analysis results with parsed JSON and raw response
        """
        try:
            # RATE LIMITING: Add delay before API call
            self._apply_rate_limiting()

            logger.info(f"Analyzing call transcript with Gemini: {base_name}")

            # Get call processing prompt from config
            call_prompt = self.config["PROMPTS"].get("CALL_TRANSCRIPT_ANALYSIS")
            if not call_prompt:
                return {
                    "text": "Call transcript analysis prompt not found in configuration",
                    "json": None,
                    "error": "Missing CALL_TRANSCRIPT_ANALYSIS prompt in config",
                }

            # Combine prompt with transcript
            full_prompt = call_prompt + "\n\nTRANSCRIPT:\n" + transcript_text

            logger.info(f"Sending call transcript to Gemini for analysis...")

            # Record the API call time
            self.last_api_call = datetime.now()

            # Generate content using call-specific prompt
            response = self.call_recording_model.generate_content(
                full_prompt,
                safety_settings=self.safety_settings,
                generation_config={
                    "temperature": 0.2,
                    "top_p": 0.9,
                    "top_k": 40,
                    "max_output_tokens": 16000,
                },
            )
            print(f"\n=== GEMINI RESPONSE DEBUG for {base_name} ===")
            print(f"Response object exists: {response is not None}")
            print(
                f"Response has text attribute: {hasattr(response, 'text') if response else 'No response'}"
            )

            if response:
                print(f"Response.text exists: {response.text is not None}")
                if response.text:
                    print(f"Response text length: {len(response.text)} characters")
                    print(f"First 200 chars: {response.text[:200]}")
                    print(f"Last 200 chars: {response.text[-200:]}")
                    print(f"Response starts with: '{response.text[:50]}'")
                    print(f"Response ends with: '{response.text[-50:]}'")
                else:
                    print("Response.text is None or empty!")

                # Check for safety/filtering issues
                if hasattr(response, "prompt_feedback"):
                    print(f"Prompt feedback: {response.prompt_feedback}")
                if hasattr(response, "candidates"):
                    print(
                        f"Number of candidates: {len(response.candidates) if response.candidates else 0}"
                    )
                    if response.candidates:
                        for i, candidate in enumerate(response.candidates):
                            print(
                                f"Candidate {i} finish_reason: {getattr(candidate, 'finish_reason', 'unknown')}"
                            )
            else:
                print("Response object is None!")
            print("=== END GEMINI RESPONSE DEBUG ===\n")
            # ============= DEBUG PRINTS END =============

            # Safety filters are disabled, so no safety block checking needed

            # Check if response text is available
            try:
                response_text = response.text
            except Exception as text_error:
                # Handle cases where response.text is not accessible
                error_msg = (
                    f"Cannot access response text for {base_name}: {str(text_error)}"
                )
                logger.error(error_msg)
                return {"text": error_msg, "json": None, "error": "TEXT_ACCESS_ERROR"}

            if not response_text:
                error_msg = f"No response from Gemini API for {base_name}"
                logger.error(error_msg)
                return {
                    "text": error_msg,
                    "json": None,
                    "error": "No response from Gemini API",
                }

            logger.info(f"Received response from Gemini for {base_name}")

            # Save raw response for debugging if output folder is provided
            if output_folder:
                try:
                    debug_file = os.path.join(
                        output_folder, f"{base_name}_raw_response.txt"
                    )
                    with open(debug_file, "w", encoding="utf-8") as f:
                        f.write(
                            f"=== RAW GEMINI RESPONSE DEBUG ===\n{response_text}\n=== END DEBUG ==="
                        )
                    logger.info(f"Saved raw Gemini response to {debug_file}")
                except Exception as debug_error:
                    logger.warning(f"Could not save debug file: {debug_error}")

            # ============= JSON PARSING DEBUG START =============
            print(f"\n=== JSON PARSING DEBUG for {base_name} ===")
            print("Starting JSON parsing...")

            try:
                parsed_json = self._extract_and_fix_call_json(response_text)
                print(f"JSON parsing successful: {parsed_json is not None}")
                if parsed_json:
                    print(
                        f"Parsed JSON keys: {list(parsed_json.keys()) if isinstance(parsed_json, dict) else 'Not a dict'}"
                    )
                else:
                    print("JSON parsing returned None")
            except Exception as parse_error:
                print(f"JSON parsing error: {str(parse_error)}")
                parsed_json = None

            print("=== END JSON PARSING DEBUG ===\n")
            # ============= JSON PARSING DEBUG END =============

            if parsed_json:
                logger.info(f"Successfully parsed JSON response for {base_name}")
                return {"text": response_text, "json": parsed_json, "success": True}
            else:
                logger.error(f"Failed to parse JSON response for {base_name}")
                return {
                    "text": response_text,
                    "json": None,
                    "error": "Failed to parse JSON response",
                }

        except Exception as e:
            error_msg = f"Error calling Gemini API for {base_name}: {str(e)}"
            print(f"\n=== GEMINI API ERROR DEBUG ===")
            print(f"Error: {str(e)}")
            print(f"Error type: {type(e)}")
            print("=== END ERROR DEBUG ===\n")
            logger.error(error_msg)
            return {"text": error_msg, "json": None, "error": str(e)}

    def _apply_rate_limiting(self):
        """Apply rate limiting to prevent quota exceeded errors"""
        if self.last_api_call:
            time_since_last_call = datetime.now() - self.last_api_call
            if time_since_last_call.total_seconds() < self.min_delay_seconds:
                sleep_time = (
                    self.min_delay_seconds - time_since_last_call.total_seconds()
                )
                logger.info(
                    f"Rate limiting: waiting {sleep_time:.1f} seconds before next API call..."
                )
                time.sleep(sleep_time)

    def _extract_and_fix_call_json(self, text: str):
        """
        Extract and fix JSON from call transcript analysis response

        Args:
            text: Text containing JSON response

        Returns:
            Parsed JSON dictionary or None if parsing fails
        """

        import re
        import json

        # First, try to find JSON pattern in the text
        json_match = re.search(r"({[\s\S]*})", text)
        if not json_match:
            logger.warning("No JSON pattern found in response")
            return None

        json_text = json_match.group(1).strip()

        # Try parsing as is
        try:
            parsed_json = json.loads(json_text)
            logger.info("Successfully parsed JSON on first attempt")
            return parsed_json

        except json.JSONDecodeError as e:
            logger.info(f"Initial JSON parsing failed: {str(e)}, attempting fixes...")

            # Try various fixing methods

            # 1. Basic fixes
            try:
                # Replace single quotes with double quotes
                fixed = json_text.replace("'", '"')
                # Fix trailing commas
                fixed = re.sub(r",(\s*[}\]])", r"\1", fixed)
                parsed_json = json.loads(fixed)
                logger.info("Successfully parsed JSON after basic fixes")
                return parsed_json

            except json.JSONDecodeError:
                logger.debug("Basic fixes failed, trying advanced fixes...")

            # 2. More aggressive fixes
            try:
                # Fix unquoted keys
                fixed = re.sub(
                    r"([{,]\s*)([a-zA-Z0-9_]+)(\s*:)", r'\1"\2"\3', json_text
                )
                # Replace single quotes with double quotes
                fixed = fixed.replace("'", '"')
                # Fix trailing commas
                fixed = re.sub(r",(\s*[}\]])", r"\1", fixed)
                parsed_json = json.loads(fixed)
                logger.info("Successfully parsed JSON after advanced fixes")
                return parsed_json

            except json.JSONDecodeError:
                logger.debug(
                    "Advanced fixes failed, attempting manual structure building..."
                )

            # 3. Last resort: Try to build a basic structure manually
            try:
                logger.info("Attempting to build JSON manually from structured text...")

                structured_json = {
                    "patients": [],
                    "practice": {},
                    "callDetails": {},
                    "additionalInformation": {},
                }

                # Extract patient name
                name_match = re.search(
                    r"(?:patient name|full name|patient\'s name)[:\s]*([A-Za-z\s\.]+)",
                    text,
                    re.IGNORECASE,
                )
                if name_match:
                    patient = {"fullName": name_match.group(1).strip()}

                    # Extract DOB if present
                    dob_match = re.search(
                        r"(?:date of birth|dob|born on)[:\s]*(\d{1,2}\/\d{1,2}\/\d{4})",
                        text,
                        re.IGNORECASE,
                    )
                    if dob_match:
                        patient["dateOfBirth"] = dob_match.group(1).strip()

                    # Add basic insurance info
                    patient["insurance"] = {}

                    # Extract insurance company if present
                    company_match = re.search(
                        r"(?:insurance company|carrier)[:\s]*([A-Za-z\s]+)",
                        text,
                        re.IGNORECASE,
                    )
                    if company_match:
                        patient["insurance"]["company"] = company_match.group(1).strip()

                    # Add the patient to the list
                    structured_json["patients"].append(patient)

                logger.info("Successfully built basic JSON structure manually")
                return structured_json

            except Exception as e:
                logger.error(f"Manual JSON building failed: {e}")
                return None
