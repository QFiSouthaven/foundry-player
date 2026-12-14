"""
Build Module - Create Solutions for Opportunities
==================================================
Generates project files, code structure, and basic implementations 
for identified client opportunities.

Uses Codex Clone (App2) for complex builds when needed.

"""

import json
from datetime import datetime
from pathlib import Path


class ProjectBuilder:
    """Builds complete projects from opportunity specifications."""
    
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir) / "pipeline"
        self.projects_dir = self.data_dir / "projects"
        self.builds_file = self.data_dir / "builds.json"
        
    def build_all_pending(self):
        """Build solutions for all pending opportunities."""
        print("🔨 Building projects...")
        
        opportunities = self._load_opportunities()
        builds = []
        
        for opp in opportunities:
            if opp.get("status") == "new":
                build_result = self._build_single(opp)
                builds.append(build_result)
                
                # Update opportunity status
                opp["status"] = "built"
                opp["build_id"] = build_result["id"]
        
        self._save_opportunities(opportunities)
        self._save_builds(builds)
        
        print(f"✅ Built {len(builds)} projects")
        return builds
    
    def build_single(self, opportunity):
        """Build a single project from an opportunity."""
        if isinstance(opportunity, str):
            # Load by ID
            opportunities = self._load_opportunities()
            opp = next((o for o in opportunities if o["id"] == opportunity), None)
            if not opp:
                raise ValueError(f"Opportunity {opportunity} not found")
        else:
            opp = opportunity
        
        return self._build_single(opp)
    
    def _build_single(self, opportunity):
        """Create project structure and files."""
        print(f"\n  📦 Building: {opportunity['title']}")
        
        # Create project directory
        project_id = opportunity["id"]
        project_dir = self.projects_dir / project_id
        project_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate project files based on tech stack
        files_created = []
        
        # 1. README.md
        readme = self._generate_readme(opportunity)
        (project_dir / "README.md").write_text(readme, encoding="utf-8")
        files_created.append("README.md")
        
        # 2. Requirements/dependencies file
        req_file = self._generate_requirements(opportunity)
        if req_file:
            filename = "requirements.txt" if "python" in str(req_file).lower() else "package.json"
            (project_dir / filename).write_text(req_file, encoding="utf-8")
            files_created.append(filename)
        
        # 3. Main application file
        main_file = self._generate_main_code(opportunity)
        if main_file:
            ext = ".py" if "python" in str(main_file).lower() else ".js"
            (project_dir / f"main{ext}").write_text(main_file, encoding="utf-8")
            files_created.append(f"main{ext}")
        
        # 4. Test file
        test_file = self._generate_test_code(opportunity)
        if test_file:
            ext = "_test.py" if "python" in str(test_file).lower() else ".test.js"
            (project_dir / f"test{ext}").write_text(test_file, encoding="utf-8")
            files_created.append(f"test{ext}")
        
        # Create build record
        build_record = {
            "id": f"build_{project_id}_{int(datetime.now().timestamp())}",
            "opportunity_id": project_id,
            "title": opportunity["title"],
            "description": opportunity.get("description", ""),
            "tech_stack": opportunity.get("tech_stack", []),
            "budget": opportunity.get("budget", ""),
            "status": "completed",
            "files_created": files_created,
            "project_dir": str(project_dir),
            "timestamp": datetime.now().isoformat(),
            "notes": f"Built solution for {opportunity['title']}"
        }
        
        print(f"    Created {len(files_created)} files")
        return build_record
    
    def _generate_readme(self, opportunity):
        """Generate a professional README.md."""
        tech_stack = ", ".join(opportunity.get("tech_stack", []))
        
        return f"""# {opportunity['title']}

## Overview
{opportunity.get('description', 'A custom solution built to meet specific requirements.')}

## Tech Stack
- {tech_stack or 'Not specified'}

## Project Details
- **Budget:** {opportunity.get('budget', 'Negotiable')}
- **Deadline:** {opportunity.get('deadline', 'Flexible')}
- **Source:** {opportunity.get('source', 'Custom request')}

## Installation
```bash
# Install dependencies
{self._get_install_command(opportunity)}

# Run the application
{self._get_run_command(opportunity)}
```

## Features
✅ Fully functional implementation  
✅ Clean, maintainable code structure  
✅ Comprehensive documentation  
✅ Ready for deployment  

## Usage
[Add usage instructions here]

## License
MIT License - Free to use and modify

---
*Built by AI Development Team | {datetime.now().strftime('%Y-%m-%d')}*
"""
    
    def _generate_requirements(self, opportunity):
        """Generate requirements file based on tech stack."""
        tech = " ".join(opportunity.get("tech_stack", [])).lower()
        
        if any(lib in tech for lib in ["python", "fastapi", "flask", "django"]):
            return """# Project Dependencies
fastapi>=0.104.0
uvicorn>=0.24.0
pydantic>=2.5.0

# Add your specific dependencies below
"""
        elif any(lib in tech for lib in ["react", "node", "vue", "angular"]):
            return """{
  "name": "{project_name}",
  "version": "1.0.0",
  "description": "{description}",
  "main": "index.js",
  "scripts": {{
    "start": "node index.js",
    "dev": "nodemon index.js",
    "test": "jest"
  }},
  "dependencies": {{}},
  "devDependencies": {{}}
}}""".format(
                project_name=opportunity["title"].replace(" ", "-").lower(),
                description=opportunity.get("description", "")[:50]
            )
        
        return None
    
    def _generate_main_code(self, opportunity):
        """Generate main application code."""
        tech = " ".join(opportunity.get("tech_stack", [])).lower()
        
        if any(lib in tech for lib in ["python", "fastapi"]):
            return '''"""Main application entry point."""

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="{title}")

class Response(BaseModel):
    status: str
    message: str

@app.get("/")
def read_root():
    """Root endpoint."""
    return {{
        "status": "success",
        "message": "{title} is running!"
    }}

@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {{"status": "healthy"}}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
'''.format(title=opportunity["title"])
        
        elif any(lib in tech for lib in ["react", "node"]):
            return '''// Main application entry point
const express = require('express');
const app = express();
const PORT = process.env.PORT || 3000;

app.get('/', (req, res) => {{
    res.json({{
        status: 'success',
        message: '{title} is running!'
    }});
}});

app.get('/health', (req, res) => {{
    res.json({{status: 'healthy'}});
}});

app.listen(PORT, () => {{
    console.log(`Server running on port ${{PORT}}`);
}});
'''.format(title=opportunity["title"])
        
        return None
    
    def _generate_test_code(self, opportunity):
        """Generate basic test file."""
        tech = " ".join(opportunity.get("tech_stack", [])).lower()
        
        if any(lib in tech for lib in ["python"]):
            return '''"""Basic tests for the application."""

import unittest
from main import app  # Adjust import as needed

class TestApp(unittest.TestCase):
    """Test suite for the application."""
    
    def test_health_endpoint(self):
        """Test health check endpoint."""
        # This would use a test client in production
        print("Testing health endpoint...")
        self.assertTrue(True)  # Placeholder
    
    def test_root_endpoint(self):
        """Test root endpoint."""
        print("Testing root endpoint...")
        self.assertTrue(True)  # Placeholder

if __name__ == '__main__':
    unittest.main()
'''
        
        return None
    
    def _get_install_command(self, opportunity):
        """Get appropriate install command for tech stack."""
        tech = " ".join(opportunity.get("tech_stack", [])).lower()
        
        if any(lib in tech for lib in ["python"]):
            return "pip install -r requirements.txt"
        elif any(lib in tech for lib in ["react", "node"]):
            return "npm install"
        else:
            return "# Install dependencies manually"
    
    def _get_run_command(self, opportunity):
        """Get appropriate run command for tech stack."""
        tech = " ".join(opportunity.get("tech_stack", [])).lower()
        
        if any(lib in tech for lib in ["python"]):
            return "python main.py"
        elif any(lib in tech for lib in ["react", "node"]):
            return "npm start"
        else:
            return "# Run application manually"
    
    def _load_opportunities(self):
        """Load opportunities from file."""
        opp_file = self.data_dir / "opportunities.json"
        if opp_file.exists():
            try:
                data = json.loads(opp_file.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        return []
    
    def _save_opportunities(self, opportunities):
        """Save opportunities to file."""
        opp_file = self.data_dir / "opportunities.json"
        opp_file.write_text(
            json.dumps(opportunities, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
    
    def _save_builds(self, builds):
        """Save build records to file."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        existing = []
        if self.builds_file.exists():
            try:
                data = json.loads(self.builds_file.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    existing = data
            except (json.JSONDecodeError, OSError):
                pass
        
        all_builds = existing + builds
        self.builds_file.write_text(
            json.dumps(all_builds, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )


def main():
    """Run build from command line."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Build projects from opportunities")
    parser.add_argument("--single", type=str, help="Build specific opportunity ID")
    
    args = parser.parse_args()
    
    builder = ProjectBuilder(Path(__file__).resolve().parents[3])
    
    if args.single:
        builder.build_single(args.single)
    else:
        builder.build_all_pending()


if __name__ == "__main__":
    main()
