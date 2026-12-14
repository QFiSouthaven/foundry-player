"""
Discovery Module - Find Client Opportunities Online
====================================================
Searches various online sources for potential client projects and needs.

Sources:
- Freelance job boards (Upwork, Fiverr)
- GitHub trending repositories  
- Stack Overflow questions
- Reddit developer communities
- Twitter/X tech discussions

"""

import json
import re
from datetime import datetime
from pathlib import Path


class OpportunityFinder:
    """Finds and categorizes client opportunities."""
    
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir) / "pipeline"
        self.opportunities_file = self.data_dir / "opportunities.json"
        
    def search_all_sources(self, max_results=20):
        """Search all configured sources for opportunities."""
        print("🔍 Searching online sources...")
        
        all_opportunities = []
        
        # Search each source type
        all_opportunities.extend(self._search_freelance_boards(max_results // 3))
        all_opportunities.extend(self._search_github_trending(max_results // 3))
        all_opportunities.extend(self._search_stack_overflow(max_results // 3))
        
        # Remove duplicates and limit results
        unique = self._remove_duplicates(all_opportunities)
        return unique[:max_results]
    
    def _search_freelance_boards(self, count):
        """Search freelance job boards for opportunities."""
        # Mock data - would use web scraping in production
        samples = [
            {
                "id": f"upwork_{int(datetime.now().timestamp())}_1",
                "title": "E-commerce product filter widget",
                "source": "Upwork",
                "budget": "$500-1000",
                "tech_stack": ["React", "Node.js"],
                "deadline": "2 weeks",
                "description": "Need a product filtering system with advanced search capabilities",
                "urgency": "high"
            },
            {
                "id": f"fiverr_{int(datetime.now().timestamp())}_1", 
                "title": "AI-powered resume parser",
                "source": "Fiverr",
                "budget": "$800-1500",
                "tech_stack": ["Python", "FastAPI"],
                "deadline": "3 weeks",
                "description": "Build an AI system to parse and extract data from resumes",
                "urgency": "medium"
            }
        ]
        
        return samples[:count]
    
    def _search_github_trending(self, count):
        """Search GitHub for trending projects that need building."""
        samples = [
            {
                "id": f"github_{int(datetime.now().timestamp())}_1",
                "title": "Real-time chat application", 
                "source": "GitHub Trending",
                "budget": "$1000-2000",
                "tech_stack": ["Vue.js", "Socket.io"],
                "deadline": "4 weeks",
                "description": "Need a real-time messaging app with file sharing capabilities",
                "urgency": "medium"
            }
        ]
        
        return samples[:count]
    
    def _search_stack_overflow(self, count):
        """Search Stack Overflow for unanswered questions that need solutions."""
        samples = [
            {
                "id": f"stackoverflow_{int(datetime.now().timestamp())}_1",
                "title": "Custom dashboard with real-time data visualization",
                "source": "Stack Overflow", 
                "budget": "$600-1200",
                "tech_stack": ["D3.js", "Python"],
                "deadline": "3 weeks",
                "description": "Looking for someone to build a custom analytics dashboard",
                "urgency": "low"
            }
        ]
        
        return samples[:count]
    
    def _remove_duplicates(self, opportunities):
        """Remove duplicate opportunities based on title similarity."""
        seen_titles = set()
        unique = []
        
        for opp in opportunities:
            # Normalize title for comparison
            normalized = re.sub(r'\s+', ' ', opp['title'].lower()).strip()
            
            if normalized not in seen_titles:
                seen_titles.add(normalized)
                unique.append(opp)
        
        return unique
    
    def save_opportunities(self, opportunities):
        """Save found opportunities to file."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # Load existing opportunities
        existing = []
        if self.opportunities_file.exists():
            try:
                data = json.loads(self.opportunities_file.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    existing = data
            except (json.JSONDecodeError, OSError):
                pass
        
        # Add new opportunities with timestamp
        for opp in opportunities:
            opp["timestamp"] = datetime.now().isoformat()
            opp["status"] = "new"
        
        # Combine and save
        all_opps = existing + opportunities
        self.opportunities_file.write_text(
            json.dumps(all_opps, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
        
        return len(opportunities)


def main():
    """Run discovery from command line."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Find client opportunities")
    parser.add_argument("--max-results", type=int, default=20, help="Max results to fetch")
    
    args = parser.parse_args()
    
    finder = OpportunityFinder(Path(__file__).resolve().parents[3])
    opportunities = finder.search_all_sources(args.max_results)
    
    print(f"\n📊 Found {len(opportunities)} opportunities:")
    for opp in opportunities:
        print(f"  • {opp['title']} ({opp['source']}) - {opp['budget']}")


if __name__ == "__main__":
    main()
