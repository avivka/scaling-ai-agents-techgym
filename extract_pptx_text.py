
import os
import re
import subprocess
import json
import glob

def extract_text_from_xml(file_path):
    try:
        # Use grep and sed to extract text within <a:t> tags
        command = f"grep -oE '<a:t>[^<]*</a:t>' '{file_path}' | sed 's/<a:t>//g;s/<\/a:t>//g'"
        result = subprocess.run(command, shell=True, capture_output=True, text=True, check=True)
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except subprocess.CalledProcessError as e:
        # print(f"Error extracting text from {file_path}: {e.stderr}")
        return []
    except FileNotFoundError:
        # print(f"File not found: {file_path}")
        return []

def get_slide_number(file_path):
    match = re.search(r'(slide|notesSlide)(\d+)\.xml$', os.path.basename(file_path))
    if match:
        return int(match.group(2))
    return None

def main():
    slides_dir = "/Users/avivkabesa/scaling-ai-agents-techgym/pptx-extracted/ppt/slides/"
    notes_dir = "/Users/avivkabesa/scaling-ai-agents-techgym/pptx-extracted/ppt/notesSlides/"

    slide_files = sorted(glob.glob(os.path.join(slides_dir, "slide*.xml")), key=get_slide_number)
    notes_files = sorted(glob.glob(os.path.join(notes_dir, "notesSlide*.xml")), key=get_slide_number)

    extracted_content = {}

    for file_path in slide_files:
        slide_num = get_slide_number(file_path)
        if slide_num is not None:
            if slide_num not in extracted_content:
                extracted_content[slide_num] = {"Slide Content": [], "Notes Content": []}
            extracted_content[slide_num]["Slide Content"] = extract_text_from_xml(file_path)

    for file_path in notes_files:
        slide_num = get_slide_number(file_path)
        if slide_num is not None:
            if slide_num not in extracted_content:
                extracted_content[slide_num] = {"Slide Content": [], "Notes Content": []}
            notes_text = extract_text_from_xml(file_path)
            # The first item in notes_text is often the slide title, which we want to ignore.
            if notes_text and notes_text[0].lower().startswith("slide "):
                notes_text = notes_text[1:]
            extracted_content[slide_num]["Notes Content"] = notes_text
            
    # Format and write the output to slides.md
    output_lines = []
    for slide_num in sorted(extracted_content.keys()):
        output_lines.append(f"---")
        output_lines.append(f"## Slide {slide_num}:")
        
        slide_content = extracted_content[slide_num]["Slide Content"]
        if slide_content:
            output_lines.append("\n### Slide Content:")
            for item in slide_content:
                output_lines.append(f"- {item}")
        
        notes_content = extracted_content[slide_num]["Notes Content"]
        if notes_content:
            output_lines.append("\n### Notes Content:")
            for item in notes_content:
                output_lines.append(f"- {item}")
        output_lines.append("\n")

    with open("slides.md", "w") as f:
        f.write('\n'.join(output_lines))

if __name__ == "__main__":
    main()
