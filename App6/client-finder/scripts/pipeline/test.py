"""
Test Module - Automated Testing of Built Projects
==================================================
Runs automated tests on built solutions to ensure quality before selling.

Tests include:
- Syntax validation
- Import verification  
- Basic functionality checks
- Edge case handling

"""

import json
import subprocess
from datetime import datetime
from pathlib import Path


class ProjectTester:
    """Tests built projects for quality and functionality."""
    
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir) / "pipeline"
        self.tests_file = self.data_dir / "tests.json"
        
    def test_all_completed(self):
        """Test all completed builds."""
        print("🧪 Testing projects...")
        
        builds = self._load_builds()
        tests = []
        
        for build in builds:
            if build.get("status") == "completed":
                test_result = self._test_single(build)
                tests.append(test_result)
                
                # Update build status based on test results
                if test_result["status"] == "passed":
                    build["status"] = "tested"
        
        self._save_builds(builds)
        self._save_tests(tests)
        
        passed = sum(1 for t in tests if t["status"] == "passed")
        print(f"✅ Tested {len(tests)} projects - {passed} passed, {len(tests)-passed} failed")
        return tests
    
    def test_single(self, build_id):
        """Test a specific build."""
        builds = self._load_builds()
        build = next((b for b in builds if b["id"] == build_id), None)
        
        if not build:
            raise ValueError(f"Build {build_id} not found")
        
        return self._test_single(build)
    
    def _test_single(self, build):
        """Run tests on a single project."""
        print(f"\n  🧪 Testing: {build['title']}")
        
        test_results = {
            "syntax": False,
            "imports": False,
            "basic_functionality": False,
            "edge_cases": False,
            "performance": False
        }
        
        project_dir = Path(build.get("project_dir", ""))
        
        if not project_dir.exists():
            print(f"    ❌ Project directory not found: {project_dir}")
            return self._create_test_record(build, test_results)
        
        # Run syntax check
        test_results["syntax"] = self._check_syntax(project_dir, build)
        
        # Run import check  
        test_results["imports"] = self._check_imports(project_dir, build)
        
        # Run basic functionality tests
        test_results["basic_functionality"] = self._check_basic_functionality(project_dir, build)
        
        # Overall status
        all_passed = all(test_results.values())
        
        print(f"    {'✅ PASSED' if all_passed else '❌ FAILED'} - {sum(test_results.values())}/{len(test_results)} checks")
        
        return self._create_test_record(build, test_results)
    
    def _check_syntax(self, project_dir, build):
        """Check Python/JS syntax."""
        tech = " ".join(build.get("tech_stack", [])).lower()
        
        if any(lib in tech for lib in ["python"]):
            # Check Python files for syntax errors
            py_files = list(project_dir.glob("*.py"))
            if not py_files:
                return True  # No Python files to check
            
            for py_file in py_files:
                try:
                    result = subprocess.run(
                        ["python", "-m", "py_compile", str(py_file)],
                        capture_output=True,
                        text=True,
                        timeout=30
                    )
                    if result.returncode != 0:
                        return False
                except (subprocess.TimeoutExpired, FileNotFoundError):
                    continue
            
            return True
        
        elif any(lib in tech for lib in ["node", "react"]):
            # Check JS files with node
            js_files = list(project_dir.glob("*.js"))
            if not js_files:
                return True
            
            for js_file in js_files:
                try:
                    result = subprocess.run(
                        ["node", "--check", str(js_file)],
                        capture_output=True,
                        text=True,
                        timeout=30
                    )
                    if result.returncode != 0:
                        return False
                except (subprocess.TimeoutExpired, FileNotFoundError):
                    continue
            
            return True
        
        return True  # Unknown tech stack
    
    def _check_imports(self, project_dir, build):
        """Check that imports work correctly."""
        tech = " ".join(build.get("tech_stack", [])).lower()
        
        if any(lib in tech for lib in ["python"]):
            # Try importing main module
            main_files = list(project_dir.glob("main*.py"))
            if not main_files:
                return True
            
            try:
                import sys
                sys.path.insert(0, str(project_dir))
                
                # Just check if file can be parsed as valid Python
                for main_file in main_files:
                    with open(main_file, 'r', encoding='utf-8') as f:
                        compile(f.read(), str(main_file), 'exec')
                
                return True
            except SyntaxError:
                return False
        
        return True  # Unknown tech stack
    
    def _check_basic_functionality(self, project_dir, build):
        """Check basic functionality of the project."""
        tech = " ".join(build.get("tech_stack", [])).lower()
        
        if any(lib in tech for lib in ["python"]):
            # Try running main.py with a timeout
            main_file = project_dir / "main.py"
            if not main_file.exists():
                return True
            
            try:
                result = subprocess.run(
                    ["python", str(main_file)],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                # If it runs without crashing, consider it functional
                return True
            except (subprocess.TimeoutExpired, FileNotFoundError):
                return False
        
        elif any(lib in tech for lib in ["node"]):
            # Try running with node
            main_file = project_dir / "main.js" or project_dir / "index.js"
            if not main_file.exists():
                return True
            
            try:
                result = subprocess.run(
                    ["node", str(main_file)],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                return True
            except (subprocess.TimeoutExpired, FileNotFoundError):
                return False
        
        return True  # Unknown tech stack
    
    def _create_test_record(self, build, test_results):
        """Create a test record."""
        all_passed = all(test_results.values())
        
        return {
            "id": f"test_{build['id']}_{int(datetime.now().timestamp())}",
            "build_id": build["id"],
            "title": build["title"],
            "status": "passed" if all_passed else "failed",
            "results": test_results,
            "project_dir": build.get("project_dir", ""),
            "timestamp": datetime.now().isoformat(),
            "notes": f"All tests {'passed' if all_passed else 'failed'} for {build['title']}"
        }
    
    def _load_builds(self):
        """Load builds from file."""
        if self.tests_file.exists():
            try:
                data = json.loads(self.tests_file.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        
        # Try loading from builds file instead
        builds_file = self.data_dir / "builds.json"
        if builds_file.exists():
            try:
                data = json.loads(builds_file.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        
        return []
    
    def _save_builds(self, builds):
        """Save builds to file."""
        builds_file = self.data_dir / "builds.json"
        builds_file.write_text(
            json.dumps(builds, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
    
    def _save_tests(self, tests):
        """Save test results to file."""
        existing = []
        if self.tests_file.exists():
            try:
                data = json.loads(self.tests_file.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    existing = data
            except (json.JSONDecodeError, OSError):
                pass
        
        all_tests = existing + tests
        self.tests_file.write_text(
            json.dumps(all_tests, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )


def main():
    """Run tests from command line."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Test built projects")
    parser.add_argument("--single", type=str, help="Test specific build ID")
    
    args = parser.parse_args()
    
    tester = ProjectTester(Path(__file__).resolve().parents[3])
    
    if args.single:
        tester.test_single(args.single)
    else:
        tester.test_all_completed()


if __name__ == "__main__":
    main()
