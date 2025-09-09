import datetime
import logging
import fitz  # PyMuPDF
import time
import os
import sys
import io

from dao.pdf_generation_dao import PdfGenerationDAO
from models import db

# Configure UTF-8 output
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

logger = logging.getLogger(__name__)


class PdfGenerationService:
    """
    Service for generating filled PDFs from stored templates
    Handles PDF field replacement using stored verification data
    """

    def __init__(self):
        self.dao = PdfGenerationDAO()

    def generate_verification_pdf(
        self, tenant_id: int, user_id: int, verification_id: int, practice_id: int
    ) -> dict:
        """
        Generate filled PDF using stored template from database with enhanced processing
        Returns dict with success status and file info
        UPDATED: Now uses the complete advanced processing logic from generate_filled_pdf_from_stored_template
        """
        logger.info(
            f"Starting enhanced PDF generation for verification_id: {verification_id}, practice_id: {practice_id}"
        )

        temp_template_path = None

        try:
            # Get template from database
            template_info = self.dao.get_template_for_practice(tenant_id, practice_id)
            if not template_info:
                raise FileNotFoundError(f"No template found for practice {practice_id}")

            logger.info(
                f"Using stored template: {template_info['template_name']} (ID: {template_info['template_id']})"
            )

            # Save template to temporary file
            timestamp = int(time.time())
            temp_template_path = (
                f"temp_template_{practice_id}_{verification_id}_{timestamp}.pdf"
            )
            with open(temp_template_path, "wb") as f:
                f.write(template_info["pdf_data"])

            # Get field data for the verification and practice
            field_data = self.dao.get_verification_field_data(
                tenant_id, verification_id, practice_id
            )
            logger.info(
                f"Field data retrieved for practice {practice_id}: {len(field_data) if field_data else 0} fields"
            )

            # DEBUG: Log specific V22.2 data
            if field_data and "V22.2" in field_data:
                logger.info(f"V22.2 DEBUG - Found in field_data: {field_data['V22.2']}")
            elif field_data:
                logger.info(
                    f"V22.2 DEBUG - NOT found in field_data. Available keys: {list(field_data.keys())}"
                )
                # Check for case variations
                for key in field_data.keys():
                    if "V22.2" in key.upper():
                        logger.info(
                            f"V22.2 DEBUG - Similar key found: '{key}' -> {field_data[key]}"
                        )
            else:
                logger.info("V22.2 DEBUG - No field data retrieved")

            # Create output directory and filename
            output_dir = "generated_pdfs"
            os.makedirs(output_dir, exist_ok=True)
            timestamp_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            output_filename = f"verification_{verification_id}_practice_{practice_id}_{timestamp_str}.pdf"
            output_path = os.path.abspath(os.path.join(output_dir, output_filename))

            # Process the PDF with ENHANCED capabilities
            total_replacements = 0

            with fitz.open(temp_template_path) as pdf:
                logger.info(f"PDF opened. Pages: {len(pdf)}")

                if field_data:
                    # Extract text and coordinates from PDF first (ENHANCED)
                    coordinates_map = self._extract_pdf_coordinates(pdf)
                    self.debug_coordinates_and_codes(coordinates_map, field_data)

                    # Process PDF using enhanced coordinate processing
                    total_replacements = self._process_pdf_with_coordinates(
                        pdf, field_data, coordinates_map
                    )
                else:
                    logger.info(
                        "No field data available - generating PDF without replacements"
                    )

                logger.info(
                    f"FINAL RESULT: {total_replacements} code replacements made for practice {practice_id}"
                )

                # Save PDF
                pdf.save(output_path)
                logger.info(f"PDF saved to: {output_path}")

            # Save PDF output to database with history tracking
            with open(output_path, "rb") as f:
                pdf_data = f.read()

            result = self.dao.save_pdf_output(
                tenant_id=tenant_id,
                verification_id=verification_id,
                practice_id=practice_id,
                patient_id=None,
                template_id=template_info["template_id"],
                pdf_data=pdf_data,
                filename=output_filename,
                fields_replaced=total_replacements,
                generated_by=user_id,
            )

            return {
                "success": True,
                "pdf_path": output_path,
                "filename": output_filename,
                "pdf_id": result["pdf_id"],
                "history_id": result.get("history_id"),
                "action": result.get("action", "generated"),
                "fields_replaced": total_replacements,
                "message": f"PDF generated successfully with {total_replacements} fields replaced",
            }

        except Exception as e:
            logger.error(f"ERROR generating PDF: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "message": f"Failed to generate PDF: {str(e)}",
            }
        finally:
            # Clean up temporary template file
            if temp_template_path and os.path.exists(temp_template_path):
                try:
                    os.remove(temp_template_path)
                    logger.info(f"Cleaned up temporary template: {temp_template_path}")
                except Exception as cleanup_error:
                    logger.warning(
                        f"Failed to cleanup temporary template: {cleanup_error}"
                    )

    def _extract_pdf_coordinates(self, pdf):
        """
        Extract text and coordinates from PDF - handling compound codes
        COMPLETE VERSION from generate_filled_pdf_from_stored_template
        """
        logger.info("Extracting text coordinates from PDF")

        coordinates_map = {
            "all_elements": [],  # All text elements with their coordinates
            "compound_elements": [],  # Elements containing multiple codes
        }

        # Process each page
        for page_num in range(len(pdf)):
            page = pdf[page_num]

            # Get all words
            words = page.get_text("words")

            # Process words
            for i, word in enumerate(words):
                text = word[4].strip()
                if not text:
                    continue

                # Create element object
                element = {
                    "page": page_num,
                    "index": i,
                    "text": text,
                    "x0": word[0],
                    "y0": word[1],
                    "x1": word[2],
                    "y1": word[3],
                }

                coordinates_map["all_elements"].append(element)
                logger.info(
                    f"Element '{text}' at position ({word[0]:.1f}, {word[1]:.1f}) on page {page_num + 1}"
                )

                # Debug logging for V50_Q1 related elements during extraction
                if "V50" in text or "_Q1" in text or "Q1" in text:
                    logger.info(
                        f"DEBUG EXTRACTION: Found V50/Q1 element '{text}' at ({word[0]:.1f}, {word[1]:.1f}, {word[2]:.1f}, {word[3]:.1f}) on page {page_num + 1}"
                    )

                # Check if this is a compound element (contains commas, slashes, ampersands, or multiple codes)
                if "," in text or "/" in text or "&" in text:
                    # Check if it contains valid code formats
                    contains_code = False
                    # Split by comma, forward slash, and ampersand
                    separators = [",", "/", "&"]
                    parts = [text]
                    for sep in separators:
                        new_parts = []
                        for part in parts:
                            new_parts.extend(part.split(sep))
                        parts = new_parts

                    for part in parts:
                        part = part.strip()
                        if self._is_valid_code_format(part):
                            contains_code = True
                            break

                    if contains_code:
                        coordinates_map["compound_elements"].append(element)
                        logger.info(
                            f"Compound element '{text}' (comma/slash/ampersand separated) at position ({word[0]:.1f}, {word[1]:.1f}) on page {page_num + 1}"
                        )

        # Log summary
        logger.info(f"Extracted {len(coordinates_map['all_elements'])} text elements")
        logger.info(
            f"Found {len(coordinates_map['compound_elements'])} compound elements"
        )

        return coordinates_map

    def _process_pdf_with_coordinates(self, pdf, code_data, coordinates_map):
        """
        Process PDF using extracted coordinates - ENHANCED compound element processing
        Now highlights unfilled codes with red blocks
        COMPLETE VERSION from generate_filled_pdf_from_stored_template
        """
        total_replacements = 0
        total_highlighted = 0  # Track highlighted unfilled codes

        # Debug: Log the code_data we received
        logger.info(f"Code data received: {list(code_data.keys())}")

        # V22.2 specific debug
        if "V22.2" in code_data:
            logger.info(f"V22.2 PROCESSING DEBUG - Data: {code_data['V22.2']}")
        else:
            logger.info(
                f"V22.2 PROCESSING DEBUG - Not found in code_data keys: {list(code_data.keys())}"
            )

        # Process each page
        for page_num in range(len(pdf)):
            page = pdf[page_num]
            page_replacements = 0
            page_highlighted = 0  # Track page-specific highlights

            # Track processed compound elements to avoid re-processing
            processed_compounds = set()
            # Track processed element coordinates (not just code names) to avoid re-processing the same element
            processed_element_coordinates = set()

            # STEP 1: Process compound elements first (this is where your codes are!)
            logger.info(
                f"Processing {len(coordinates_map['compound_elements'])} compound elements on page {page_num + 1}"
            )

            for element in coordinates_map["compound_elements"]:
                if element["page"] != page_num:
                    continue

                element_text = element["text"]
                element_id = f"{element['x0']:.1f},{element['y0']:.1f}"

                # Skip if already processed
                if element_id in processed_compounds:
                    continue

                logger.info(f"Examining compound element: '{element_text}'")

                # Extract codes from this element - handle different separators
                codes_found_in_element = []

                # Handle multiple separator formats: "V1,V2", "V1/V2", "V1&V2", "V1 V2"
                clean_text = element_text.replace("{", "").replace("}", "")

                # Split by multiple possible separators
                import re

                # Split by comma, slash, ampersand, or spaces (but keep the codes intact)
                parts = re.split(r"[,/&\s]+", clean_text)
                parts = [part.strip() for part in parts if part.strip()]

                for part in parts:
                    part_upper = part.upper().strip()

                    # Check if this part matches any of our codes
                    if part_upper in code_data:
                        codes_found_in_element.append(part_upper)
                        logger.info(
                            f"Found matching code '{part_upper}' in compound element"
                        )

                # Check for ALL codes in the compound element (not just ones with data)
                all_codes_in_element = []
                for part in parts:
                    part_upper = part.upper().strip()
                    if self._is_valid_code_format(part_upper):
                        all_codes_in_element.append(part_upper)

                # Track this compound element coordinate as processed
                element_coord_key = f"{element['x0']:.1f},{element['y0']:.1f},{element['x1']:.1f},{element['y1']:.1f}"
                processed_element_coordinates.add(element_coord_key)

                # Separate codes with values from codes without values
                codes_with_values = [
                    code for code in all_codes_in_element if code in code_data
                ]
                codes_without_values = [
                    code for code in all_codes_in_element if code not in code_data
                ]

                if codes_without_values:
                    logger.info(
                        f"Found codes WITHOUT values in compound: {codes_without_values}"
                    )

                # If we found matching codes, process this compound element
                if codes_found_in_element:
                    logger.info(
                        f"Processing compound element '{element_text}' with codes: {codes_found_in_element}"
                    )

                    # Start with the original text
                    original_text = element_text
                    new_text = original_text
                    codes_replaced = 0

                    # Smart replacement logic: if only one code in a pair has a value, remove the unused code
                    import re

                    # Check if this is a paired compound (like V24.6/V24.4 or V5 & V4)
                    if ("/" in element_text or "&" in element_text) and len(
                        codes_found_in_element
                    ) == 1:
                        # This is a pair where only one code has a value
                        code = codes_found_in_element[0]
                        data = code_data[code]
                        field_type = data.get("replace_type", "replace")
                        value = data.get("value", "")

                        if field_type == "replace" and value:
                            logger.info(
                                f"Smart replacement: Replacing entire pair '{element_text}' with single value '{value}' for code '{code}'"
                            )
                            new_text = (
                                value  # Replace entire compound with just the value
                            )
                            codes_replaced = 1
                            logger.info(f"Text after smart replacement: '{new_text}'")
                    else:
                        # Standard replacement for multiple codes or non-paired compounds
                        # Process replacements more carefully to avoid text corruption
                        replacement_map = {}

                        # First, collect all valid replacements
                        for code in codes_found_in_element:
                            data = code_data[code]
                            field_type = data.get("replace_type", "replace")
                            value = data.get("value", "")

                            if field_type == "replace" and value:
                                replacement_map[code] = value
                                logger.info(
                                    f"Will replace '{code}' with '{value}' in compound element"
                                )

                        # Check if we have all codes with values, or should use formatted replacement
                        if len(replacement_map) == len(codes_found_in_element):
                            # All codes have values - create a formatted replacement
                            values = [
                                replacement_map[code] for code in codes_found_in_element
                            ]

                            # Detect the original separator from the element text
                            original_separator = ","  # default
                            if "/" in element_text:
                                original_separator = "/"
                            elif "&" in element_text:
                                original_separator = " & "

                            # Create properly formatted replacement text
                            if len(values) == 1:
                                new_text = values[0]
                            else:
                                new_text = original_separator.join(values)

                            codes_replaced = len(replacement_map)
                            logger.info(
                                f"Formatted compound replacement: '{element_text}' -> '{new_text}'"
                            )

                        else:
                            # Some codes don't have values - do individual replacements carefully
                            # Sort codes by length (longest first) to avoid partial replacements
                            sorted_codes = sorted(
                                replacement_map.keys(), key=len, reverse=True
                            )

                            for code in sorted_codes:
                                value = replacement_map[code]
                                logger.info(
                                    f"Replacing '{code}' with '{value}' in compound element"
                                )

                                # Create a pattern that matches the code with word boundaries
                                pattern = r"\b" + re.escape(code) + r"\b"

                                # Replace the code but preserve separators
                                old_text = new_text
                                new_text = re.sub(
                                    pattern, value, new_text, flags=re.IGNORECASE
                                )

                                if old_text != new_text:
                                    codes_replaced += 1
                                    logger.info(
                                        f"Text after replacing '{code}': '{new_text}'"
                                    )
                                else:
                                    logger.warning(
                                        f"No replacement made for '{code}' - pattern may not match"
                                    )

                    # If we made replacements, update the PDF
                    if codes_replaced > 0:
                        word = (
                            element["x0"],
                            element["y0"],
                            element["x1"],
                            element["y1"],
                            original_text,
                        )

                        success = self._replace_text_in_pdf(
                            page, word, original_text, new_text
                        )
                        if success:
                            page_replacements += codes_replaced
                            processed_compounds.add(element_id)

                            # DO NOT mark standalone instances as processed - let them be handled independently
                            # This allows the same code (e.g., V22.1) to be replaced in both compound and standalone contexts
                            logger.info(
                                f"Compound replacement successful. Standalone instances of {codes_found_in_element} will be processed independently."
                            )

                            logger.info(
                                f"SUCCESS: Replaced {codes_replaced} codes in compound element"
                            )
                        else:
                            logger.warning(
                                f"Failed to replace text in compound element"
                            )
                elif codes_without_values and not codes_with_values:
                    # This compound element has only codes without values - highlight it with red
                    logger.info(
                        f"Highlighting compound element '{element_text}' with unfilled codes: {codes_without_values}"
                    )
                    if self._highlight_unfilled_code(page, element):
                        page_highlighted += len(codes_without_values)
                        processed_compounds.add(element_id)
                        logger.info(
                            f"SUCCESS: Highlighted compound element with {len(codes_without_values)} unfilled codes"
                        )
                else:
                    logger.info(
                        f"No matching codes found in compound element '{element_text}'"
                    )

            # STEP 2: Process individual/standalone fields (if any exist outside compounds)
            logger.info(f"Processing individual fields on page {page_num + 1}")

            for code, data in code_data.items():
                # The DAO returns 'replace_type' not 'field_type'
                field_type = data.get("replace_type", "replace")
                value = data.get("value", "")

                logger.info(
                    f"FIELD DEBUG: Processing individual field: '{code}' -> '{value}' (type: {field_type})"
                )
                logger.info(f"FIELD DEBUG: Full data for '{code}': {data}")

                # Extra debug for V22.2
                if code == "V22.2":
                    logger.info(
                        f"V22.2 FIELD DEBUG: About to process V22.2 with value='{value}', field_type='{field_type}'"
                    )

                # NOTE: We want to process ALL instances, so we remove the logic that skips
                # standalone instances just because the code appeared in a compound elsewhere

                # Find standalone instances of this code
                code_elements = []
                for element in coordinates_map["all_elements"]:
                    if (
                        element["page"] == page_num
                        and element["text"].upper() == code.upper()
                    ):
                        # Check if this specific element coordinate was already processed
                        element_coord_key = f"{element['x0']:.1f},{element['y0']:.1f},{element['x1']:.1f},{element['y1']:.1f}"

                        if element_coord_key not in processed_element_coordinates:
                            code_elements.append(element)
                            # Mark this specific coordinate as processed
                            processed_element_coordinates.add(element_coord_key)
                            logger.info(
                                f"Found standalone code '{code}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                            )
                        else:
                            logger.info(
                                f"Skipping already processed element '{code}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                            )

                # Process standalone instances
                if code_elements:
                    # Extra debug for V22.2
                    if code == "V22.2":
                        logger.info(
                            f"V22.2 INSTANCES DEBUG: Found {len(code_elements)} instances of V22.2"
                        )
                        for i, elem in enumerate(code_elements):
                            logger.info(
                                f"V22.2 INSTANCE {i + 1}: at ({elem['x0']:.1f}, {elem['y0']:.1f}) text='{elem['text']}'"
                            )
                else:
                    if code == "V22.2":
                        logger.info(
                            f"V22.2 INSTANCES DEBUG: NO instances found for V22.2"
                        )

                if code_elements:
                    if field_type == "replace":
                        # Special handling for deductible fields (.5) with Yes/No values
                        if code.upper().endswith(".5") and value.upper() in [
                            "YES",
                            "NO",
                        ]:
                            logger.info(
                                f"DEDUCTIBLE SIMPLIFIED: Processing field '{code}' with value '{value}'"
                            )
                            logger.info(
                                f"Code is now positioned directly over Yes/No text - simple replacement"
                            )

                            # Simple replacement - code is positioned directly over the Yes/No option
                            instances_replaced = 0
                            for code_element in code_elements:
                                logger.info(
                                    f"Replacing deductible code '{code}' with '{value}' at ({code_element['x0']:.1f}, {code_element['y0']:.1f})"
                                )

                                word = (
                                    code_element["x0"],
                                    code_element["y0"],
                                    code_element["x1"],
                                    code_element["y1"],
                                    code_element["text"],
                                )

                                success = self._replace_text_in_pdf(
                                    page, word, code_element["text"], str(value)
                                )
                                if success:
                                    page_replacements += 1
                                    instances_replaced += 1
                                    logger.info(
                                        f"SUCCESS: Replaced deductible code '{code}' with '{value}'"
                                    )

                            if instances_replaced > 0:
                                logger.info(
                                    f"TOTAL: Replaced {instances_replaced} instances of deductible field '{code}' with '{value}'"
                                )
                        else:
                            # Regular replacement for non-deductible fields
                            instances_replaced = 0
                            for code_element in code_elements:
                                logger.info(
                                    f"Replacing standalone '{code}' with '{value}' at ({code_element['x0']:.1f}, {code_element['y0']:.1f})"
                                )

                                word = (
                                    code_element["x0"],
                                    code_element["y0"],
                                    code_element["x1"],
                                    code_element["y1"],
                                    code_element["text"],
                                )

                                success = self._replace_text_in_pdf(
                                    page, word, code_element["text"], str(value)
                                )
                                if success:
                                    page_replacements += 1
                                    instances_replaced += 1
                                    logger.info(
                                        f"SUCCESS: Replaced standalone '{code}' with '{value}' at ({code_element['x0']:.1f}, {code_element['y0']:.1f})"
                                    )

                        if instances_replaced > 0:
                            logger.info(
                                f"TOTAL: Replaced {instances_replaced} instances of '{code}' with '{value}'"
                            )

                    elif field_type == "circle":
                        # UPDATED LOGIC: Find the code first, then circle the appropriate value near it
                        logger.info(
                            f"CIRCLE DEBUG: Starting circle processing for code '{code}' with value '{value}' (field_type: {field_type})"
                        )
                        logger.info(
                            f"CIRCLE DEBUG: code_elements found: {len(code_elements) if code_elements else 0}"
                        )

                        # Handle different case variations of the exact value first, then equivalents as fallback
                        search_values = [value]  # Start with exact value
                        value_lower = value.lower()

                        # Add case variations of the exact value and handle special mappings
                        if value_lower == "we do":
                            search_values.extend(
                                ["We do", "WE DO", "we do", "DO", "Do", "do"]
                            )
                        elif value_lower == "we do not":
                            search_values.extend(
                                [
                                    "We do not",
                                    "WE DO NOT",
                                    "we do not",
                                    "DO NOT",
                                    "Do not",
                                    "do not",
                                ]
                            )
                        elif value_lower == "met":
                            # MET should circle "Yes"
                            search_values.extend(["Yes", "YES", "yes", "Y", "y"])
                            logger.info(f"Mapping MET to Yes/Y for circling")
                        elif value_lower == "not met":
                            # NOT MET should circle "No"
                            search_values.extend(["No", "NO", "no", "N", "n"])
                            logger.info(f"Mapping NOT MET to No/N for circling")
                        elif value_lower == "yes":
                            search_values.extend(["Yes", "YES", "yes"])
                        elif value_lower == "no":
                            search_values.extend(["No", "NO", "no"])
                        elif value_lower == "y":
                            search_values.extend(["Y", "y"])
                        elif value_lower == "n":
                            search_values.extend(["N", "n"])

                        # Define equivalents for fallback (only if exact matches not found)
                        equivalent_values = []
                        if value_lower in ["y", "yes", "met"]:
                            equivalent_values.extend(["We do", "WE DO", "we do"])
                        elif value_lower in ["n", "no", "not met"]:
                            equivalent_values.extend(
                                ["We do not", "WE DO NOT", "we do not"]
                            )
                        elif value_lower in ["we do", "wedo"]:
                            equivalent_values.extend(["Yes", "YES", "yes", "Y", "y"])
                        elif value_lower in [
                            "we do not",
                            "wedonot",
                            "we don't",
                            "wedont",
                        ]:
                            equivalent_values.extend(["No", "NO", "no", "N", "n"])

                        logger.info(
                            f"CIRCLE DEBUG: Search values for '{value}': {search_values}"
                        )

                        # If we have code elements, use proximity-based circling
                        if code_elements:
                            logger.info(
                                f"CIRCLE DEBUG: Processing {len(code_elements)} code elements"
                            )
                            logger.info(
                                f"Found {len(code_elements)} instances of code '{code}' on page {page_num + 1}"
                            )

                            # Find all value instances on the page - prioritize exact matches
                            value_elements = []
                            exact_match_found = False

                            # First pass: Look for exact matches
                            for element in coordinates_map["all_elements"]:
                                if element["page"] == page_num:
                                    # Check for exact match or if value is part of options (e.g., "Yes/No")
                                    if element["text"] in search_values:
                                        value_elements.append(element)
                                        exact_match_found = True
                                        logger.info(
                                            f"Found exact value '{element['text']}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                                        )
                                    elif any(
                                        search_val in element["text"]
                                        for search_val in search_values
                                    ):
                                        # Handle cases like "Yes/No", "We do/We do not", etc.
                                        value_elements.append(element)
                                        exact_match_found = True
                                        logger.info(
                                            f"Found value in options '{element['text']}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                                        )
                                    # Special handling for separate "DO" and "DO NOT" elements in participation text
                                    elif (
                                        value_lower == "we do"
                                        and element["text"] == "DO"
                                    ):
                                        # For "we do", prefer the "DO" that's closer to x=80 (We DO, not DO NOT)
                                        if (
                                            element["x0"] < 90
                                        ):  # First DO should be around x=79.8
                                            value_elements.append(element)
                                            exact_match_found = True
                                            logger.info(
                                                f"Found first DO element for 'we do': '{element['text']}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                                            )
                                    elif (
                                        value_lower == "we do not"
                                        and element["text"] == "NOT"
                                    ):
                                        # For "we do not", look for the "NOT" element (DO NOT)
                                        value_elements.append(element)
                                        exact_match_found = True
                                        logger.info(
                                            f"Found NOT element for 'we do not': '{element['text']}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                                        )

                            # If no exact matches found, try equivalent values as fallback
                            if not exact_match_found and equivalent_values:
                                logger.info(
                                    f"No exact matches found for '{value}', trying equivalent values: {equivalent_values}"
                                )
                                for element in coordinates_map["all_elements"]:
                                    if element["page"] == page_num:
                                        if element["text"] in equivalent_values:
                                            value_elements.append(element)
                                            logger.info(
                                                f"Found equivalent value '{element['text']}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                                            )
                                        elif any(
                                            equiv_val in element["text"]
                                            for equiv_val in equivalent_values
                                        ):
                                            value_elements.append(element)
                                            logger.info(
                                                f"Found equivalent value in options '{element['text']}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                                            )

                            if not value_elements:
                                logger.warning(
                                    f"No values matching '{value}' (exact or equivalent) found on page {page_num + 1}"
                                )
                                continue

                            # For each code element, find the closest value and circle it
                            circles_drawn = 0
                            for code_element in code_elements:
                                code_x = (code_element["x0"] + code_element["x1"]) / 2
                                code_y = (code_element["y0"] + code_element["y1"]) / 2

                                logger.info(
                                    f"Processing code '{code}' at ({code_x:.1f}, {code_y:.1f})"
                                )

                                # Find the closest value to this code
                                best_match = None
                                best_distance = float("inf")

                                for value_element in value_elements:
                                    value_x = (
                                        value_element["x0"] + value_element["x1"]
                                    ) / 2
                                    value_y = (
                                        value_element["y0"] + value_element["y1"]
                                    ) / 2

                                    # Calculate distance
                                    distance = (
                                        (value_x - code_x) ** 2
                                        + (value_y - code_y) ** 2
                                    ) ** 0.5

                                    logger.info(
                                        f"Distance from code '{code}' to value '{value_element['text']}': {distance:.1f}"
                                    )

                                    if distance < best_distance:
                                        best_distance = distance
                                        best_match = value_element

                                # Circle the closest value
                                if best_match:
                                    logger.info(
                                        f"Best match for code '{code}': '{best_match['text']}' at distance {best_distance:.1f}"
                                    )

                                    # Check if this is an options text (contains separators)
                                    options_text = best_match["text"]
                                    if any(
                                        sep in options_text
                                        for sep in ["/", " / ", "|", "&", ",", " or "]
                                    ):
                                        # This is an options field - use _circle_option_in_pdf
                                        word_info = (
                                            best_match["x0"],
                                            best_match["y0"],
                                            best_match["x1"],
                                            best_match["y1"],
                                        )

                                        if self._circle_option_in_pdf(
                                            page, word_info, options_text, value
                                        ):
                                            circles_drawn += 1
                                            logger.info(
                                                f"SUCCESS: Circled option '{value}' in '{options_text}' near code '{code}'"
                                            )
                                    else:
                                        # This is a standalone value - use _circle_word
                                        word = (
                                            best_match["x0"],
                                            best_match["y0"],
                                            best_match["x1"],
                                            best_match["y1"],
                                            best_match["text"],
                                        )

                                        if self._circle_word(page, word):
                                            circles_drawn += 1
                                            logger.info(
                                                f"SUCCESS: Circled standalone value '{best_match['text']}' near code '{code}'"
                                            )
                                else:
                                    logger.warning(
                                        f"No suitable value found near code '{code}'"
                                    )

                            if circles_drawn > 0:
                                page_replacements += circles_drawn
                                logger.info(
                                    f"SUCCESS: Drew {circles_drawn} circles for code '{code}' with value '{value}'"
                                )
                            else:
                                logger.warning(
                                    f"Failed to circle any values for code '{code}'"
                                )
                        else:
                            logger.warning(
                                f"CIRCLE DEBUG: No instances of code '{code}' found on page {page_num + 1} - cannot locate where to circle value '{value}'"
                            )
                else:
                    logger.info(
                        f"No standalone instances of '{code}' found on page {page_num + 1}"
                    )

            # STEP 3: Find and highlight any remaining unfilled codes (standalone codes without values)
            logger.info(
                f"Checking for unfilled standalone codes on page {page_num + 1}"
            )
            logger.info(f"Total codes in database: {len(code_data.keys())}")
            logger.info(f"Database codes (first 20): {list(code_data.keys())[:20]}")
            unfilled_codes_found = []

            for element in coordinates_map["all_elements"]:
                if element["page"] != page_num:
                    continue

                element_text = element["text"].upper().strip()
                element_coord_key = f"{element['x0']:.1f},{element['y0']:.1f},{element['x1']:.1f},{element['y1']:.1f}"

                # Debug logging for V50_Q1 related elements
                if (
                    "V50" in element_text
                    or "_Q1" in element_text
                    or "Q1" in element_text
                ):
                    logger.info(
                        f"DEBUG V50_Q1: Found element '{element_text}' at ({element['x0']:.1f}, {element['y0']:.1f}, {element['x1']:.1f}, {element['y1']:.1f})"
                    )
                    logger.info(
                        f"DEBUG V50_Q1: Is valid code format: {self._is_valid_code_format(element_text)}"
                    )
                    logger.info(
                        f"DEBUG V50_Q1: In code_data: {element_text in code_data}"
                    )
                    logger.info(
                        f"DEBUG V50_Q1: Already processed: {element_coord_key in processed_element_coordinates}"
                    )

                # Check if this is a valid code format and hasn't been processed yet
                if (
                    self._is_valid_code_format(element_text)
                    and element_coord_key not in processed_element_coordinates
                ):
                    # This is an unprocessed code - check if it has data
                    if element_text not in code_data:
                        unfilled_codes_found.append(element_text)
                        logger.info(
                            f"Found unfilled standalone code: '{element_text}' at ({element['x0']:.1f}, {element['y0']:.1f})"
                        )

                        # Highlight this unfilled code with red block
                        if self._highlight_unfilled_code(page, element):
                            page_highlighted += 1
                            processed_element_coordinates.add(element_coord_key)
                            logger.info(
                                f"SUCCESS: Highlighted unfilled code '{element_text}'"
                            )

            if unfilled_codes_found:
                logger.info(
                    f"Summary of unfilled codes on page {page_num + 1}: {unfilled_codes_found}"
                )

            logger.info(
                f"Made {page_replacements} replacements and {page_highlighted} highlights on page {page_num + 1}"
            )
            total_replacements += page_replacements
            total_highlighted += page_highlighted

        logger.info(
            f"FINAL RESULT: {total_replacements} replacements and {total_highlighted} unfilled codes highlighted"
        )
        return total_replacements

    def debug_coordinates_and_codes(self, coordinates_map, code_data):
        """
        Debug method to help understand what's in coordinates_map vs code_data
        """
        logger.info("=== DEBUG: Coordinates vs Code Data ===")

        logger.info(f"Code data keys: {list(code_data.keys())}")

        logger.info("Compound elements found:")
        for i, element in enumerate(coordinates_map["compound_elements"]):
            logger.info(
                f"  {i}: '{element['text']}' at ({element['x0']:.1f}, {element['y0']:.1f})"
            )

            # Check what codes might be in this element
            clean_text = element["text"].replace("{", "").replace("}", "")
            parts = [part.strip().upper() for part in clean_text.split(",")]

            matches = []
            for part in parts:
                if part in code_data:
                    matches.append(part)

            if matches:
                logger.info(f"    -> Contains matching codes: {matches}")
            else:
                logger.info(f"    -> No matching codes found in: {parts}")

        logger.info("=== END DEBUG ===")

    def _is_valid_code_format(self, text):
        """
        Updated to handle .1, .2, .3 suffix codes properly
        """
        text = text.upper().strip()

        # V codes: V1, V2, V24, V159.1, V24.1, V24.2, etc.
        if text.startswith("V") and len(text) >= 2:
            num_part = text[1:]
            # Allow decimal points in the number part
            if num_part.replace(".", "").isdigit():
                return True

        # PMS codes: PMS1, PMS2, PMS1.1, PMS1.2, etc.
        if text.startswith("PMS") and len(text) >= 4:
            num_part = text[3:]
            # Allow decimal points in the number part
            if num_part.replace(".", "").isdigit():
                return True

        # INS codes: INS1, INS2, INS1.1, etc.
        if text.startswith("INS") and len(text) >= 4:
            num_part = text[3:]
            if num_part.replace(".", "").isdigit():
                return True

        # PAT codes: PAT1, PAT2, PAT1.1, etc.
        if text.startswith("PAT") and len(text) >= 4:
            num_part = text[3:]
            if num_part.replace(".", "").isdigit():
                return True

        # DOB codes: DOB1, DOB2, DOB1.1, etc.
        if text.startswith("DOB") and len(text) >= 4:
            num_part = text[3:]
            if num_part.replace(".", "").isdigit():
                return True

        # POL codes: POL1, POL2, POL1.1, etc.
        if text.startswith("POL") and len(text) >= 4:
            num_part = text[3:]
            if num_part.replace(".", "").isdigit():
                return True

        # BEN codes: BEN1, BEN2, BEN1.1, etc.
        if text.startswith("BEN") and len(text) >= 4:
            num_part = text[3:]
            if num_part.replace(".", "").isdigit():
                return True

        # Question format codes: V50_Q1, V47_Q1, PMS1_Q2, etc.
        if "_Q" in text:
            parts = text.split("_Q")
            if len(parts) == 2:
                prefix_part = parts[0]
                question_num = parts[1]

                # Check if question number is valid (should be digits)
                if question_num.isdigit():
                    # Check if prefix follows standard code patterns
                    # V codes with question format: V1_Q1, V24_Q1, V159_Q2, etc.
                    if prefix_part.startswith("V") and len(prefix_part) >= 2:
                        num_part = prefix_part[1:]
                        if num_part.replace(".", "").isdigit():
                            return True

                    # PMS codes with question format: PMS1_Q1, PMS2_Q1, etc.
                    elif prefix_part.startswith("PMS") and len(prefix_part) >= 4:
                        num_part = prefix_part[3:]
                        if num_part.replace(".", "").isdigit():
                            return True

                    # INS codes with question format: INS1_Q1, INS2_Q1, etc.
                    elif prefix_part.startswith("INS") and len(prefix_part) >= 4:
                        num_part = prefix_part[3:]
                        if num_part.replace(".", "").isdigit():
                            return True

                    # PAT codes with question format: PAT1_Q1, PAT2_Q1, etc.
                    elif prefix_part.startswith("PAT") and len(prefix_part) >= 4:
                        num_part = prefix_part[3:]
                        if num_part.replace(".", "").isdigit():
                            return True

                    # DOB codes with question format: DOB1_Q1, DOB2_Q1, etc.
                    elif prefix_part.startswith("DOB") and len(prefix_part) >= 4:
                        num_part = prefix_part[3:]
                        if num_part.replace(".", "").isdigit():
                            return True

                    # POL codes with question format: POL1_Q1, POL2_Q1, etc.
                    elif prefix_part.startswith("POL") and len(prefix_part) >= 4:
                        num_part = prefix_part[3:]
                        if num_part.replace(".", "").isdigit():
                            return True

                    # BEN codes with question format: BEN1_Q1, BEN2_Q1, etc.
                    elif prefix_part.startswith("BEN") and len(prefix_part) >= 4:
                        num_part = prefix_part[3:]
                        if num_part.replace(".", "").isdigit():
                            return True

        return False

    def _circle_option_in_pdf(self, page, word_info, original_text, option_value):
        """
        Circle a specific option in a set of options in PDF
        For example, "Prev / Basic / Major" with option_value "Prev" would circle "Prev"
        """
        try:
            logger.info(f"Circling option '{option_value}' in '{original_text}'")

            if not option_value:
                logger.warning(f"Empty option value for '{original_text}'")
                return False

            # Get word rectangle
            word_rect = fitz.Rect(word_info[:4])

            # Normalize text for comparison
            original_text = original_text.strip()
            option_value = option_value.strip()

            # Get font size for proper circle sizing
            font_size = self._estimate_font_size_from_context(page, word_rect)

            # Various possible formats: "Prev / Basic / Major", "Yes/No", "We do / We do not", etc.
            separators = ["/", " / ", " ", ",", "|", "&", " or "]

            # Find all separators that appear in the text
            used_separators = [sep for sep in separators if sep in original_text]

            if used_separators:
                # Use the first separator found
                separator = used_separators[0]
                options = [opt.strip() for opt in original_text.split(separator)]
                logger.info(f"Split options using separator '{separator}': {options}")
            else:
                # No separator found, treat the whole text as one option
                options = [original_text]

                # Only circle if the entire text matches the option value
                if original_text.lower() == option_value.lower():
                    # Circle the entire word
                    padding = font_size * 0.2
                    circle_rect = fitz.Rect(
                        word_rect.x0 - padding,
                        word_rect.y0 - padding,
                        word_rect.x1 + padding,
                        word_rect.y1 + padding,
                    )

                    # Draw a circle around the option
                    center_x = (circle_rect.x0 + circle_rect.x1) / 2
                    center_y = (circle_rect.y0 + circle_rect.y1) / 2
                    radius = max(circle_rect.width, circle_rect.height) / 2

                    page.draw_circle(
                        center=(center_x, center_y),
                        radius=radius,
                        color=(1, 0, 0),  # Red color
                        width=1.5,  # Line width
                        fill=None,  # No fill
                    )

                    logger.info(f"Successfully circled entire text '{original_text}'")
                    return True
                else:
                    logger.warning(
                        f"No separators found and text doesn't match option value"
                    )
                    return False

            # Find the option to circle
            target_option = None
            option_index = -1

            # Look for an exact match or any option containing our value
            # Handle multi-word options like "We do" and "We do not"
            for i, opt in enumerate(options):
                opt_lower = opt.lower().strip()
                option_value_lower = option_value.lower().strip()

                # Direct match
                if opt_lower == option_value_lower:
                    target_option = opt
                    option_index = i
                    break

                # Handle equivalent mappings
                elif option_value_lower in [
                    "y",
                    "yes",
                    "we do",
                    "wedo",
                ] and opt_lower in ["y", "yes", "we do", "wedo"]:
                    target_option = opt
                    option_index = i
                    break

                elif option_value_lower in [
                    "n",
                    "no",
                    "we do not",
                    "wedonot",
                    "we don't",
                    "wedont",
                ] and opt_lower in [
                    "n",
                    "no",
                    "we do not",
                    "wedonot",
                    "we don't",
                    "wedont",
                ]:
                    target_option = opt
                    option_index = i
                    break

                # Fallback: partial match
                elif option_value_lower in opt_lower:
                    target_option = opt
                    option_index = i
                    break

            if target_option is None:
                logger.warning(
                    f"Option '{option_value}' not found in options: {options}"
                )
                return False

            # Calculate the position of the target option
            if option_index == 0:
                # First option
                option_start = 0
                option_end = len(target_option)
            else:
                # Find position of this option in original text
                start_pos = 0
                for i in range(option_index):
                    start_pos = original_text.find(options[i], start_pos) + len(
                        options[i]
                    )
                    start_pos = original_text.find(separator, start_pos) + len(
                        separator
                    )

                option_start = start_pos
                option_end = option_start + len(target_option)

            # Calculate the rectangle for the target option
            x_ratio_start = option_start / len(original_text)
            x_ratio_end = option_end / len(original_text)

            option_rect = fitz.Rect(
                word_rect.x0 + (word_rect.width * x_ratio_start),
                word_rect.y0,
                word_rect.x0 + (word_rect.width * x_ratio_end),
                word_rect.y1,
            )

            # Add padding
            padding = font_size * 0.2
            circle_rect = fitz.Rect(
                option_rect.x0 - padding,
                option_rect.y0 - padding,
                option_rect.x1 + padding,
                option_rect.y1 + padding,
            )

            # Draw circle
            center_x = (circle_rect.x0 + circle_rect.x1) / 2
            center_y = (circle_rect.y0 + circle_rect.y1) / 2
            radius = max(circle_rect.width, circle_rect.height) / 2

            page.draw_circle(
                center=(center_x, center_y),
                radius=radius,
                color=(1, 0, 0),  # Red color
                width=1.5,  # Line width
                fill=None,  # No fill
            )

            logger.info(
                f"Successfully circled option '{target_option}' in '{original_text}'"
            )
            return True

        except Exception as e:
            logger.error(f"Error circling option: {e}", exc_info=True)
            return False

    def _circle_word(self, page, word):
        """
        Circle a specific word in the PDF
        """
        try:
            # Get word rectangle
            word_rect = fitz.Rect(word[:4])

            # Get font size
            font_size = self._estimate_font_size_from_context(page, word_rect)

            # Add padding
            padding = font_size * 0.2
            circle_rect = fitz.Rect(
                word_rect.x0 - padding,
                word_rect.y0 - padding,
                word_rect.x1 + padding,
                word_rect.y1 + padding,
            )

            # Draw circle
            center_x = (circle_rect.x0 + circle_rect.x1) / 2
            center_y = (circle_rect.y0 + circle_rect.y1) / 2
            radius = max(circle_rect.width, circle_rect.height) / 2

            page.draw_circle(
                center=(center_x, center_y),
                radius=radius,
                color=(1, 0, 0),  # Red color
                width=1.5,
                fill=None,
            )

            logger.info(
                f"Drew circle at ({center_x:.1f}, {center_y:.1f}) with radius {radius:.1f}"
            )
            return True

        except Exception as e:
            logger.error(f"Error circling word: {e}")
            return False

    def _replace_text_in_pdf(self, page, word_info, original_text, replacement_text):
        """
        Replace text in PDF with precise alignment matching original text baseline
        """
        try:
            logger.info(f"Replacing '{original_text}' with '{replacement_text}'")

            # Allow empty replacement text for removal cases
            if replacement_text == "":
                logger.info(f"Empty replacement text - will remove '{original_text}'")
                # Just draw white rectangle to hide the text
                word_rect = fitz.Rect(word_info[:4])
                page.draw_rect(word_rect, color=None, fill=(1, 1, 1), width=0)
                return True

            # Get word rectangle
            word_rect = fitz.Rect(word_info[:4])

            # Estimate font size from context
            original_font_size = self._estimate_font_size_from_context(page, word_rect)

            # Smart font size adjustment based on text length and available space
            original_text_width = self._estimate_text_width(
                original_text, original_font_size
            )
            replacement_text_width = self._estimate_text_width(
                replacement_text, original_font_size
            )

            # Calculate optimal font size - keep closer to original
            if (
                replacement_text_width > word_rect.width * 1.5
            ):  # Only shrink if really necessary
                # Scale down font size to fit
                scale_factor = (word_rect.width * 1.3) / replacement_text_width
                font_size = max(6, original_font_size * scale_factor)
            elif len(replacement_text) > len(original_text) * 2:
                # For significantly longer text, reduce font size slightly
                font_size = max(6, original_font_size * 0.9)
            else:
                # Use original font size
                font_size = original_font_size

            logger.info(
                f"Using font size: {font_size:.1f} (original was {original_font_size:.1f})"
            )

            # Calculate overlay rectangle based on text content
            # For compound elements, we need to accommodate potentially longer replacement text
            replacement_text_width = self._estimate_text_width(
                replacement_text, font_size
            )
            original_rect_width = word_rect.width

            # Determine if we need extra width for the replacement
            if replacement_text_width > original_rect_width:
                # Replacement is longer - extend the rectangle but not excessively
                extra_width = min(
                    replacement_text_width - original_rect_width,
                    original_rect_width * 0.5,
                )
                overlay_width = original_rect_width + extra_width + 2  # Small padding
            else:
                # Replacement fits within original bounds
                overlay_width = original_rect_width + 2  # Minimal padding

            overlay_rect = fitz.Rect(
                word_rect.x0 - 1,  # Minimal left padding
                word_rect.y0,  # Exact top alignment
                word_rect.x0 + overlay_width,  # Dynamic width based on content
                word_rect.y1,  # Exact bottom alignment
            )

            logger.info(
                f"Text overlay area: ({overlay_rect.x0:.1f}, {overlay_rect.y0:.1f}, {overlay_rect.x1:.1f}, {overlay_rect.y1:.1f})"
            )

            # Draw white rectangle to cover only the text area
            page.draw_rect(
                overlay_rect,
                color=None,  # No border
                fill=(1, 1, 1),  # White fill
                width=0,  # No border width
            )

            # Calculate precise text baseline position
            # PyMuPDF text positioning: y coordinate is the baseline
            # The original text baseline is approximately at y1 - (height * 0.2)
            text_baseline = word_rect.y1 - (word_rect.height * 0.2)

            logger.info(
                f"Positioning text: rect=({word_rect.x0:.1f}, {word_rect.y0:.1f}, {word_rect.x1:.1f}, {word_rect.y1:.1f}), baseline={text_baseline:.1f}"
            )

            insertion_point = fitz.Point(word_rect.x0, text_baseline)

            # Insert new text with precise alignment
            result = page.insert_text(
                insertion_point,
                replacement_text,
                fontsize=font_size,
                fontname="helv",  # Use Helvetica for consistency
                color=(0, 0, 1),  # Blue color
            )

            if result:
                logger.info(
                    f"Successfully replaced '{original_text}' with '{replacement_text}' using font size {font_size:.1f}"
                )
                return True
            else:
                logger.warning(f"Failed to insert replacement text")
                return False

        except Exception as e:
            logger.error(f"Error replacing text: {e}", exc_info=True)
            return False

    def _estimate_font_size_from_context(self, page, target_rect):
        """
        Estimate font size by analyzing text at the exact same position
        """
        try:
            # Get all text blocks with font information
            blocks = page.get_text("dict")

            # Find the block containing our target rectangle
            target_fontsize = 10  # Better default fallback
            best_match_distance = float("inf")

            for block in blocks.get("blocks", []):
                if "lines" not in block:
                    continue

                for line in block["lines"]:
                    line_rect = fitz.Rect(line["bbox"])

                    # Check if this line overlaps with our target (more precise)
                    if line_rect.intersects(target_rect):
                        # Calculate distance to find the closest match
                        center_target = (
                            (target_rect.x0 + target_rect.x1) / 2,
                            (target_rect.y0 + target_rect.y1) / 2,
                        )
                        center_line = (
                            (line_rect.x0 + line_rect.x1) / 2,
                            (line_rect.y0 + line_rect.y1) / 2,
                        )

                        distance = (
                            (center_target[0] - center_line[0]) ** 2
                            + (center_target[1] - center_line[1]) ** 2
                        ) ** 0.5

                        if distance < best_match_distance:
                            for span in line.get("spans", []):
                                if span.get("size"):
                                    target_fontsize = span["size"]
                                    best_match_distance = distance
                                    logger.info(
                                        f"Detected font size: {target_fontsize} from overlapping text at distance {distance:.1f}"
                                    )

            # If no direct overlap found, look for text on the same line (same y-coordinate)
            if best_match_distance == float("inf"):
                for block in blocks.get("blocks", []):
                    if "lines" not in block:
                        continue

                    for line in block["lines"]:
                        line_rect = fitz.Rect(line["bbox"])

                        # Check if on same horizontal line (y coordinates close)
                        if (
                            abs(line_rect.y0 - target_rect.y0) < 5
                            and abs(line_rect.y1 - target_rect.y1) < 5
                        ):
                            for span in line.get("spans", []):
                                if span.get("size"):
                                    target_fontsize = span["size"]
                                    logger.info(
                                        f"Detected font size: {target_fontsize} from same-line text"
                                    )
                                    return target_fontsize

            logger.info(f"Using font size: {target_fontsize}")
            return target_fontsize

        except Exception as e:
            logger.warning(f"Could not estimate font size: {e}")
            return 10  # Safe default

    def _highlight_unfilled_code(self, page, element):
        """
        Highlight an unfilled code with a precisely aligned red rectangle
        """
        try:
            logger.info(
                f"Highlighting unfilled code: '{element['text']}' at ({element['x0']:.1f}, {element['y0']:.1f})"
            )

            # Get the exact rectangle for the code text
            code_rect = fitz.Rect(
                element["x0"], element["y0"], element["x1"], element["y1"]
            )

            # First, cover the original code text with white to hide it
            page.draw_rect(
                code_rect,
                color=None,  # No border
                fill=(1, 1, 1),  # White fill to hide text
                width=0,  # No border width
            )

            # Draw a red rectangle exactly where the text was (no padding for precise alignment)
            # Use a lighter red fill for better visibility
            page.draw_rect(
                code_rect,
                color=(0.6, 0, 0),  # Dark red border
                fill=(1, 0.8, 0.8),  # Light red fill for better visibility
                width=0.5,  # Border width
            )

            logger.info(
                f"Successfully created red highlight for unfilled code '{element['text']}'"
            )
            return True

        except Exception as e:
            logger.error(f"Error highlighting unfilled code: {e}", exc_info=True)
            return False

    def _estimate_text_width(self, text, fontsize=8):
        """
        Estimate text width more accurately with improved character classification
        """
        if not text:
            return 0

        # More accurate character width multipliers for Helvetica font
        char_widths = {
            "narrow": 0.25,  # i, l, f, t, ., ,, :, ;, !, |, [, ], (, ), j, I
            "normal": 0.55,  # Most characters, numbers, uppercase
            "wide": 0.85,  # m, w, M, W, @, &
            "space": 0.28,  # space character
            "digit": 0.55,  # numbers are generally uniform width
        }

        width = 0
        for char in text:
            if char in "ijlft.,:;!|[]()1IJ":
                width += char_widths["narrow"] * fontsize
            elif char in "mwMW@&":
                width += char_widths["wide"] * fontsize
            elif char == " ":
                width += char_widths["space"] * fontsize
            elif char.isdigit():
                width += char_widths["digit"] * fontsize
            else:
                width += char_widths["normal"] * fontsize

        # Add a small safety margin
        return width * 1.05

    def get_generated_pdfs(
        self, tenant_id: int, verification_id: int = None, practice_id: int = None
    ):
        """Get list of generated PDFs with optional filters"""
        try:
            return self.dao.get_generated_pdfs(tenant_id, verification_id, practice_id)
        except Exception as e:
            logger.error(f"Error getting generated PDFs: {str(e)}")
            raise

    def get_pdf_content(self, tenant_id: int, pdf_id: int):
        """Get PDF content by ID"""
        try:
            return self.dao.get_pdf_content(tenant_id, pdf_id)
        except Exception as e:
            logger.error(f"Error getting PDF content: {str(e)}")
            raise

    def track_download(self, tenant_id: int, pdf_id: int, user_id: int):
        """Track when a PDF is downloaded"""
        try:
            success = self.dao.track_pdf_download(pdf_id, user_id)
            if success:
                logger.info(f"Download tracked for PDF {pdf_id} by user {user_id}")
                return {"success": True, "message": "Download tracked successfully"}
            else:
                logger.warning(f"Failed to track download for PDF {pdf_id}")
                return {"success": False, "message": "Failed to track download"}
        except Exception as e:
            logger.error(f"Error tracking download: {str(e)}")
            raise
