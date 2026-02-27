import os
import io
import json
import traceback
from flask import Flask, request, jsonify, render_template, send_from_directory
from werkzeug.utils import secure_filename

app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = 'uploads'

ALLOWED_EXTENSIONS = {'pdf', 'docx', 'doc'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('templates', exist_ok=True)
os.makedirs('static', exist_ok=True)


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/parse', methods=['POST'])
def parse_resume():
    if 'resume' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['resume']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    if not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type. Please upload PDF or DOCX.'}), 400

    try:
        from pyresparser import ResumeParser
        file_bytes = file.read()
        file_ext = os.path.splitext(secure_filename(file.filename))[1]
        bio = io.BytesIO(file_bytes)
        bio.name = f'resume{file_ext}'

        parser = ResumeParser(bio)
        data = parser.get_extracted_data()

        # Clean up data for JSON serialization
        result = {}
        for key, value in data.items():
            if value is None:
                result[key] = None
            elif isinstance(value, list):
                result[key] = [str(v) for v in value]
            else:
                result[key] = str(value)

        return jsonify({'success': True, 'data': result})

    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/rank', methods=['POST'])
def rank_resumes():
    job_description = request.form.get('job_description', '')
    files = request.files.getlist('resumes')

    if not job_description:
        return jsonify({'error': 'Job description is required'}), 400

    if not files or all(f.filename == '' for f in files):
        return jsonify({'error': 'Please upload at least one resume'}), 400

    try:
        from pyresparser import ResumeParser
        from rank_candidate import sort_candidates
        import pandas as pd

        candidates = []
        for file in files:
            if file and allowed_file(file.filename):
                file_bytes = file.read()
                file_ext = os.path.splitext(secure_filename(file.filename))[1]
                bio = io.BytesIO(file_bytes)
                bio.name = f'resume{file_ext}'

                parser = ResumeParser(bio)
                data = parser.get_extracted_data()
                skills = data.get('skills') or []
                candidates.append({
                    'Name': data.get('name') or file.filename,
                    'Email': data.get('email') or 'N/A',
                    'Skills': ', '.join(skills) if skills else ''
                })

        if not candidates:
            return jsonify({'error': 'No valid resumes processed'}), 400

        df = pd.DataFrame(candidates)
        ranked_df = sort_candidates(job_description, df)
        ranked_df.sort_values(by='Score', ascending=False, inplace=True)

        result = ranked_df.to_dict(orient='records')
        # Ensure score is rounded nicely
        for r in result:
            if 'Score' in r:
                r['Score'] = round(float(r['Score']), 2)

        return jsonify({'success': True, 'ranked': result})

    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    print("AI Resume Screening & Ranking System")
    print("=" * 45)
    print("   Running at: http://127.0.0.1:5000")
    print("=" * 45)
    app.run(debug=True, host='0.0.0.0', port=5000)
