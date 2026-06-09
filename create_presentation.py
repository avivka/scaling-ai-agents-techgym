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

        # Extract slide content and notes
        slide_content_match = re.search(r'### Slide Content:\s*(.*?)(?:### Notes Content:|\Z)', slide_text, re.DOTALL)
        slide_content_raw = slide_content_match.group(1).strip() if slide_content_match else ""

        notes_content_match = re.search(r'### Notes Content:\s*(.*)', slide_text, re.DOTALL)
        notes_content = notes_content_match.group(1).strip() if notes_content_match else ""

        slide_layout_index = 0 if len(prs.slides) == 0 else 2 # Use TITLE for first slide, TITLE_AND_BODY for others
        slide_layout = prs.slide_layouts[slide_layout_index]
        slide = prs.slides.add_slide(slide_layout)
        
        content_lines = [line.strip() for line in slide_content_raw.split('\n') if line.strip()]
        
        slide_title_text = "Untitled"
        if content_lines:
            slide_title_text = content_lines[0].replace('-', '').strip()
            
            # Set the title
            title = slide.shapes.title
            title.text = slide_title_text
            
            # Add content to the body placeholder
            # Assuming the body placeholder is the second placeholder (index 1) in 'TITLE_AND_BODY' layout
            if len(slide.placeholders) > 1:
                body = slide.placeholders[1]
                tf = body.text_frame
                tf.clear() # Clear existing text
                
                # Add remaining lines as bullet points
                for line in content_lines[1:]:
                    p = tf.add_paragraph()
                    p.text = line.replace('-', '').strip()
                    p.level = 0 # Main bullet point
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
