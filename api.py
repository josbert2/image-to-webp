import os
import io
import uuid
import base64
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from werkzeug.utils import secure_filename
from PIL import Image
import image_to_webp

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'temp_uploads')
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024 # 50MB max upload

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

@app.route('/api/v1/convert', methods=['POST'])
def convert_image():
    """
    Endpoint to convert an uploaded image file to WebP.
    Expects multipart/form-data with 'image' field.
    Opcional args: 'quality' (int), 'lossless' (bool)
    """
    if 'image' not in request.files:
        return jsonify({'error': 'No image file provided in request'}), 400

    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    quality = int(request.form.get('quality', 80))
    lossless = str(request.form.get('lossless', 'false')).lower() == 'true'

    if file:
        session_id = str(uuid.uuid4())[:8]
        original_filename = secure_filename(file.filename)
        input_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{session_id}_{original_filename}")
        
        file.save(input_path)
        
        output_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{session_id}_converted.webp")

        try:
            success, _, result_path = image_to_webp.convert_to_webp(
                input_path,
                output_path=output_path,
                quality=quality,
                preserve_timestamps=False,
                lossless=lossless,
            )

            if success and os.path.exists(result_path):
                # Send the generated WebP file directly as a binary response
                response = send_file(
                    result_path,
                    mimetype='image/webp',
                    as_attachment=True,
                    download_name=f"{os.path.splitext(original_filename)[0]}.webp"
                )
                
                # Clean up temp files after request
                @response.call_on_close
                def cleanup():
                    for path in [input_path, result_path]:
                        if os.path.exists(path):
                            try:
                                os.remove(path)
                            except:
                                pass
                                
                return response
            else:
                return jsonify({'error': f'Conversion failed: {result_path}'}), 500

        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            # We clean up above, but just in case of failure early:
            if not success and os.path.exists(input_path):
                try:
                    os.remove(input_path)
                except:
                    pass


@app.route('/api/v1/convert-base64', methods=['POST'])
def convert_base64():
    """
    Endpoint to convert base64 image data to WebP.
    Expects JSON body: { "image": "base64_string", "quality": 80, "lossless": false }
    Returns JSON body: { "image": "webp_base64_string" }
    """
    data = request.get_json()
    if not data or 'image' not in data:
        return jsonify({'error': 'No image data provided in request body'}), 400

    base64_data = data['image']
    quality = int(data.get('quality', 80))
    lossless = bool(data.get('lossless', False))

    try:
        # If there's a data URI scheme like 'data:image/jpeg;base64,...', strip it
        if ',' in base64_data:
            base64_data = base64_data.split(',')[1]

        image_data = base64.b64decode(base64_data)
        
        # Open with PIL directly from memory
        image = Image.open(io.BytesIO(image_data))
        
        # Convert to WebP in memory
        output_buffer = io.BytesIO()
        image.save(output_buffer, format='WEBP', quality=quality, lossless=lossless)
        output_buffer.seek(0)
        
        # Encode back to base64
        webp_base64 = base64.b64encode(output_buffer.getvalue()).decode('utf-8')
        
        return jsonify({
            'success': True,
            'image': f"data:image/webp;base64,{webp_base64}"
        })

    except Exception as e:
        return jsonify({'error': f'Invalid image data or conversion failed: {str(e)}'}), 400

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
