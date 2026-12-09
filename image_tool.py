import re
from pathlib import Path
from datetime import datetime
from google.genai import types
from gemini_live import client

IMAGE_MODEL = "gemini-nano-banana-2.1"
OUTPUT_DIR = Path(__file__).parent / "generated_images"


# Windows forbids characters like ?, :, *, or / in filenames.
# _slugify strips punctuation, converts spaces to underscores, and trims the text to 30 characters
# so a spoken prompt like "A cat: flying in space?" becomes a safe filename like 20261208_193012_a_cat_flying_in_space.png.
def _slugify(text: str, max_len: int = 30):
    clean = re.sub(r"[^a-zA-Z0-9\s]", "", text).strip().lower()
    slug = re.sub(r"\s+", "_", clean)
    return slug[:max_len] or "image"

async def generate_and_save_image(prompt: str, aspect_ratio: str = "1:1") -> str:

    if not prompt.strip():
        return "No Image description was provided."

    # exist_ok=True creates generated_images/ if it does not exist yet,
    # and does nothing (instead of crashing with FileExistsError) if the folder already exists.
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        # using await client.aio... lets the server keep streaming audio while waiting 3–5 seconds for the image to generate.
        response = await client.aio.models.generate_content(
            model=IMAGE_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(
                    aspect_ratio=aspect_ratio,
                ),
            ),
        )

        for candidate in response.candidates or []:

            if not candidate.content or candidate.content.parts:
                continue

            for part in candidate.content.parts:
                if part.inline_data and part.inline_data.data:
                    mime_type = part.inline_data.mime_type or "image/png"
                    ext = "jpg" if "jpeg" in mime_type or "jpg" in mime_type else "png"
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    file_name = f"{timestamp}_{_slugify(prompt)}.{ext}"
                    file_path = OUTPUT_DIR / file_name

                    file_path.write_bytes(part.inline_data.data)

                    print(f"Image saved to: {file_path}")
                    return f"Image generated and saved as {file_name} inside the generated_images folder."

        return "The model did not return an image. Try rephrasing the prompt."

    except Exception as e:
        print("Error in generate_and_save_image: ", e)
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            return "Image generation failed because the API key is on the free tier, which does not include image generation quota."
        return f"Failed to generate image due to an API error."