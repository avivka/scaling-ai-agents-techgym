import xml.etree.ElementTree as ET
import re

def extract_text_from_xml(file_path):
    """
    Extracts all text from <a:t> tags within an XML file.
    """
    texts = []
    try:
        tree = ET.parse(file_path)
        root = tree.getroot()
        # Find all <a:t> elements within the XML
        for text_element in root.findall(".//{http://schemas.openxmlformats.org/drawingml/2006/main}t"):
            text = text_element.text
            if text and text.strip():
                texts.append(text.strip())
    except FileNotFoundError:
        pass # No notes file might exist for some slides
    except ET.ParseError as e:
        print(f"Error parsing XML file {file_path}: {e}")
    return texts

def main():
    base_path = "/Users/avivkabesa/scaling-ai-agents-techgym/pptx-extracted/ppt/"
    output_content = []

    # There are 41 slides based on the previous glob search
    for i in range(1, 42): # Iterate from slide1.xml to slide41.xml
        slide_file = f"{base_path}slides/slide{i}.xml"
        notes_file = f"{base_path}notesSlides/notesSlide{i}.xml"

        slide_texts = extract_text_from_xml(slide_file)
        notes_texts = extract_text_from_xml(notes_file)

        # Filter out "Slide Number Placeholder" content from notes if it exists
        notes_texts = [text for text in notes_texts if not re.match(r'^\d+$', text.strip())]


        if slide_texts or notes_texts: # Only include slides that have content or notes
            output_content.append(f"---")
            output_content.append(f"## Slide {i}:")

            output_content.append(f"### Slide Content:")
            if slide_texts:
                for text in slide_texts:
                    output_content.append(f"- {text}")
            else:
                output_content.append(f"- (No slide content)")

            output_content.append(f"\n### Notes Content:")
            if notes_texts:
                for text in notes_texts:
                    output_content.append(f"- {text}")
            else:
                output_content.append(f"- (No notes content)")
            output_content.append(f"---")

    with open("slides.md", "w") as f:
        f.write("\n".join(output_content))

if __name__ == "__main__":
    main()
