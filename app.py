import os
from flask import Flask, render_template, request, send_file, jsonify, url_for
from werkzeug.utils import secure_filename
import image_to_webp
from config import Config, PRESET_PROFILES
import shutil
import uuid

app = Flask(__name__)
# Configurations
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'static', 'uploads')
app.config['OUTPUT_FOLDER'] = os.path.join(os.path.dirname(__file__), 'static', 'output')
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024 # 50MB max upload

# Ensure directories exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)

# Helper function to clear old files
def clear_folders():
    for folder in [app.config['UPLOAD_FOLDER'], app.config['OUTPUT_FOLDER']]:
        for filename in os.listdir(folder):
            if filename == '.gitkeep':
                continue
            file_path = os.path.join(folder, filename)
            try:
                if os.path.isfile(file_path) or os.path.islink(file_path):
                    os.unlink(file_path)
                elif os.path.isdir(file_path):
                    shutil.rmtree(file_path)
            except Exception as e:
                pass


@app.route('/')
def index():
    config = Config()
    profiles = list(PRESET_PROFILES.keys()) + list(config.config.get('custom_profiles', {}).keys())
    return render_template('index.html', profiles=profiles, presets=PRESET_PROFILES)

@app.route('/convert', methods=['POST'])
def convert():
    if 'file' not in request.files:
        return jsonify({'error': 'No se encontró archivo'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No se seleccionó archivo'}), 400

    # Get conversion settings from form
    quality = int(request.form.get('quality', 80))
    lossless = request.form.get('lossless') == 'true'
    preserve_timestamps = request.form.get('preserve_timestamps') == 'true'
    prefix = request.form.get('prefix', '')
    suffix = request.form.get('suffix', '')

    if file:
        # Generate unique id to prevent filename collisions for multiple users
        session_id = str(uuid.uuid4())[:8]
        original_filename = secure_filename(file.filename)
        input_file_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{session_id}_{original_filename}")
        
        file.save(input_file_path)

        # Generate output filename
        name_no_ext, _ = os.path.splitext(original_filename)
        out_filename = f"{prefix}{name_no_ext}{suffix}.webp"
        output_file_path = os.path.join(app.config['OUTPUT_FOLDER'], f"{session_id}_{out_filename}")

        try:
            # Convert using existing script logic
            success, _, result_path = image_to_webp.convert_to_webp(
                input_file_path,
                output_path=output_file_path,
                quality=quality,
                preserve_timestamps=preserve_timestamps,
                lossless=lossless,
                prefix=prefix,
                suffix=suffix
            )

            if success and result_path:
                download_url = url_for('static', filename=f"output/{session_id}_{out_filename}")
                
                # Calculate size savings
                size_before = os.path.getsize(input_file_path)
                size_after = os.path.getsize(result_path)
                reduction = ((size_before - size_after) / size_before) * 100

                return jsonify({
                    'success': True,
                    'downloadUrl': download_url,
                    'filename': out_filename,
                    'originalSize': size_before,
                    'newSize': size_after,
                    'reduction': round(reduction, 1)
                })
            else:
                return jsonify({'error': f'Error en conversión: {result_path}'}), 500
                
        except Exception as e:
            return jsonify({'error': str(e)}), 500

@app.route('/scan_directory', methods=['POST'])
def scan_directory():
    data = request.json
    input_dir = data.get('input_dir')
    recursive = data.get('recursive', False)
    
    if not input_dir or not os.path.exists(input_dir) or not os.path.isdir(input_dir):
        return jsonify({'error': 'Directorio inválido o no existe'}), 400
        
    supported_formats = {'.png', '.jpg', '.jpeg'}
    found_files = []
    
    if recursive:
        for root, _, files in os.walk(input_dir):
            for file in files:
                ext = os.path.splitext(file)[1].lower()
                if ext in supported_formats:
                    found_files.append(os.path.join(root, file))
    else:
        for file in os.listdir(input_dir):
            file_path = os.path.join(input_dir, file)
            if os.path.isfile(file_path):
                ext = os.path.splitext(file)[1].lower()
                if ext in supported_formats:
                    found_files.append(file_path)
                    
    return jsonify({'files': found_files})

@app.route('/convert_local_file', methods=['POST'])
def convert_local_file():
    data = request.json
    input_path = data.get('input_path')
    output_dir = data.get('output_dir')
    
    if not input_path or not os.path.isfile(input_path):
         return jsonify({'error': 'Archivo de entrada inválido'}), 400
    if not output_dir:
         return jsonify({'error': 'Debe especificar el directorio de salida'}), 400
         
    # Ensure base output dir exists
    os.makedirs(output_dir, exist_ok=True)
    
    quality = int(data.get('quality', 80))
    lossless = data.get('lossless', False)
    preserve_timestamps = data.get('preserve_timestamps', True)
    prefix = data.get('prefix', '')
    suffix = data.get('suffix', '')
    
    original_filename = os.path.basename(input_path)
    name_no_ext, _ = os.path.splitext(original_filename)
    out_filename = f"{prefix}{name_no_ext}{suffix}.webp"
    
    # Recreate structure if input_dir is provided
    base_input_dir = data.get('base_input_dir')
    if base_input_dir and input_path.startswith(base_input_dir):
        rel_path = os.path.relpath(os.path.dirname(input_path), base_input_dir)
        final_out_dir = os.path.join(output_dir, rel_path)
    else:
        final_out_dir = output_dir
        
    os.makedirs(final_out_dir, exist_ok=True)
    output_file_path = os.path.join(final_out_dir, out_filename)
    
    try:
        success, _, result_path = image_to_webp.convert_to_webp(
            input_path,
            output_path=output_file_path,
            quality=quality,
            preserve_timestamps=preserve_timestamps,
            lossless=lossless,
            prefix=prefix,
            suffix=suffix
        )
        if success and result_path:
            size_before = os.path.getsize(input_path)
            size_after = os.path.getsize(result_path)
            reduction = ((size_before - size_after) / size_before) * 100
            
            return jsonify({
                'success': True,
                'filename': original_filename,
                'out_path': result_path,
                'reduction': round(reduction, 1)
            })
        else:
            return jsonify({'error': str(result_path)}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/browse_directory', methods=['GET'])
def browse_directory():
    try:
        import tkinter as tk
        from tkinter import filedialog
        
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes('-topmost', True)
        except:
            pass
        folder_path = filedialog.askdirectory(title="Seleccione una Carpeta")
        root.destroy()
        
        if folder_path:
            return jsonify({'path': folder_path})
        return jsonify({'path': ''})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    # Clear old files on startup for local debugging
    clear_folders()
    app.run(debug=True, port=5555)
