import re
from pptx import Presentation
from pptx.util import Inches
from pptx.enum.text import MSO_AUTO_SIZE

def create_presentation_from_markdown(markdown_file, template_pptx_file, output_pptx_file):
    prs = Presentation(template_pptx_file)
    
    with open(markdown_file, 'r', encoding='utf-8') as f:
        content = f.read()

    slides_data = content.split('---\n')

    # Remove the first element if it's empty (due to starting with '---')
    if slides_data and not slides_data[0].strip():
        slides_data = slides_data[1:]

    for slide_text in slides_data:
        if not slide_text.strip():
            continue

        # Extract slide title from "## Slide N: Title"
        title_match = re.search(r'## Slide \d+:\s*(.*)', slide_text)
        slide_title_text = title_match.group(1).strip() if title_match else "Untitled"

        # Extract slide content (supports both "### Slide Content:" and "### Slide Content")
        slide_content_match = re.search(r'### Slide Content:?\s*(.*?)(?:### Notes(?:\s+Content)?:?|\Z)', slide_text, re.DOTALL)
        slide_content_raw = slide_content_match.group(1).strip() if slide_content_match else ""

        # Extract notes (supports both "### Notes Content:" and "### Notes")
        notes_content_match = re.search(r'### Notes(?:\s+Content)?:?\s*(.*)', slide_text, re.DOTALL)
        notes_content = notes_content_match.group(1).strip() if notes_content_match else ""

        slide_layout_index = 0 if len(prs.slides) == 0 else 2 # Use TITLE for first slide, TITLE_AND_BODY for others
        slide_layout = prs.slide_layouts[slide_layout_index]
        slide = prs.slides.add_slide(slide_layout)

        content_lines = [line.strip() for line in slide_content_raw.split('\n') if line.strip()]

        # Set the title from the ## heading
        title = slide.shapes.title
        title.text = slide_title_text

        # Add content to the body placeholder
        if content_lines and len(slide.placeholders) > 1:
            body = slide.placeholders[1]
            tf = body.text_frame
            tf.clear()

            for line in content_lines:
                p = tf.add_paragraph()
                # Strip leading "- " for bullet points
                clean_line = re.sub(r'^-\s+', '', line)
                p.text = clean_line
                p.level = 0
        elif not content_lines:
            pass  # Section divider slides may have no bullet content
        else:
            print(f"Warning: No body placeholder found for slide titled: {slide_title_text}. Content might not be added.")

        # Add notes to the speaker notes
        if notes_content:
            try:
                slide.notes_slide.notes_text_frame.text = notes_content
            except AttributeError:
                print(f"Warning: Could not add notes to a slide due to missing notes_slide for slide titled: {slide_title_text}")


    prs.save(output_pptx_file)

if __name__ == "__main__":
    create_presentation_from_markdown('slides.md', 'TechGym #5 Template.pptx', 'designed_presentation_with_template.pptx')
