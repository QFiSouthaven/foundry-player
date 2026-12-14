"""
Sell Module - Outreach and Sales Pipeline
==========================================
Creates personalized outreach campaigns for tested projects.
Manages communication across multiple channels.

Channels:
- Email
- LinkedIn  
- Upwork/Freelance platforms
- Twitter/X

"""

import json
from datetime import datetime
from pathlib import Path


class OutreachManager:
    """Manages outreach campaigns for sold projects."""
    
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir) / "pipeline"
        self.outreach_file = self.data_dir / "outreach.json"
        
    def create_all_outreach(self):
        """Create outreach for all tested projects."""
        print("💰 Creating outreach campaigns...")
        
        tests = self._load_tests()
        outreach_items = []
        
        for test in tests:
            if test.get("status") == "passed":
                # Check if already has outreach
                existing_outreach = self._load_outreach()
                has_outreach = any(o["build_id"] == test["build_id"] 
                                 for o in existing_outreach)
                
                if not has_outreach:
                    outreach_item = self._create_single_outreach(test)
                    outreach_items.append(outreach_item)
        
        self._save_outreach(outreach_items)
        print(f"✅ Created {len(outreach_items)} new outreach campaigns")
        return outreach_items
    
    def create_single(self, build_id):
        """Create outreach for a specific build."""
        tests = self._load_tests()
        test = next((t for t in tests if t["build_id"] == build_id), None)
        
        if not test:
            raise ValueError(f"Test record for build {build_id} not found")
        
        return self._create_single_outreach(test)
    
    def _create_single_outreach(self, test_record):
        """Create personalized outreach campaign."""
        print(f"\n  📧 Creating outreach: {test_record['title']}")
        
        # Generate personalized pitch
        pitch = self._generate_pitch(test_record)
        
        # Create multi-channel outreach plan
        channels = [
            {
                "type": "email",
                "subject": f"Custom Solution for Your {test_record['title']} Project",
                "content": pitch,
                "status": "draft"
            },
            {
                "type": "linkedin", 
                "message": self._generate_linkedin_message(test_record),
                "status": "draft"
            },
            {
                "type": "upwork",
                "proposal": self._generate_upwork_proposal(test_record),
                "status": "draft"
            }
        ]
        
        outreach_item = {
            "id": f"outreach_{test_record['build_id']}_{int(datetime.now().timestamp())}",
            "build_id": test_record["build_id"],
            "title": test_record["title"],
            "description": test_record.get("notes", ""),
            "status": "draft",
            "channels": channels,
            "priority": "high" if "urgent" in str(test_record).lower() else "medium",
            "timestamp": datetime.now().isoformat(),
            "notes": f"Outreach created for {test_record['title']}"
        }
        
        print(f"    Created multi-channel outreach plan")
        return outreach_item
    
    def _generate_pitch(self, test_record):
        """Generate personalized email pitch."""
        return f"""Subject: Custom Solution for Your {test_record['title']} Project

Hi there!

I noticed you're looking for a {test_record['title']}. I've just built and tested 
a complete solution that matches your requirements perfectly.

🎯 What's Included:
• Fully functional implementation ready to deploy
• Clean, maintainable code structure  
• Comprehensive documentation
• All tests passing - quality guaranteed
• Competitive pricing within your budget range

💡 Why Choose This Solution:
• Built specifically for your use case
• Modern tech stack for scalability
• Quick turnaround time
• Ongoing support available

I'd love to show you a demo and discuss how we can make this work for you. 
Would you be interested in seeing it in action?

Best regards,
Your AI Development Team

P.S. I can also customize this further based on your specific needs!"""
    
    def _generate_linkedin_message(self, test_record):
        """Generate LinkedIn connection message."""
        return f"""Hi! I just built a {test_record['title']} that might be perfect for what you need. 

It's fully tested and ready to deploy. Would love to share it with you - interested in seeing a demo?

{test_record.get('notes', '')}"""
    
    def _generate_upwork_proposal(self, test_record):
        """Generate Upwork/freelance platform proposal."""
        return f"""Hi! I've just completed a {test_record['title']} that matches your project requirements perfectly.

✅ What I'm offering:
- Complete, tested solution ready to deploy
- Clean, maintainable code
- Full documentation included
- Quick turnaround time

I can show you a live demo and make any customizations you need. Let's discuss how we can work together!

Looking forward to hearing from you."""
    
    def _load_tests(self):
        """Load test records from file."""
        tests_file = self.data_dir / "tests.json"
        if tests_file.exists():
            try:
                data = json.loads(tests_file.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        return []
    
    def _load_outreach(self):
        """Load existing outreach records."""
        if self.outreach_file.exists():
            try:
                data = json.loads(self.outreach_file.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        return []
    
    def _save_outreach(self, new_items):
        """Save outreach records to file."""
        existing = self._load_outreach()
        all_items = existing + new_items
        
        self.outreach_file.write_text(
            json.dumps(all_items, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )


def main():
    """Run outreach from command line."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Create outreach campaigns")
    parser.add_argument("--single", type=str, help="Create outreach for specific build ID")
    
    args = parser.parse_args()
    
    manager = OutreachManager(Path(__file__).resolve().parents[3])
    
    if args.single:
        manager.create_single(args.single)
    else:
        manager.create_all_outreach()


if __name__ == "__main__":
    main()
