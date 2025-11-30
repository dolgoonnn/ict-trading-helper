"""
Interactive Pre-Trade Checklist

Forces traders to go through checklist before every trade.
No skipping allowed.
"""
from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import json


@dataclass
class ChecklistItem:
    id: str
    category: str
    question: str
    required: bool = True
    help_text: str = ""


class PreTradeChecklist:
    """
    Interactive pre-trade checklist that must be completed before trading
    """

    # Define all checklist items
    ITEMS = [
        # Market Context
        ChecklistItem(
            id="htf_bias",
            category="Market Context",
            question="Is the HTF (4H) bias clear? (Bullish/Bearish)",
            help_text="Look for HH+HL (bullish) or LH+LL (bearish) structure"
        ),
        ChecklistItem(
            id="liquidity_swept",
            category="Market Context",
            question="Has liquidity been swept?",
            help_text="Price should have taken out stops (equal highs/lows)"
        ),
        ChecklistItem(
            id="in_killzone",
            category="Market Context",
            question="Are we in a kill zone? (London/NY)",
            help_text="Best: London 07-10 UTC, NY 12-15 UTC"
        ),

        # Technical Setup
        ChecklistItem(
            id="choch_confirmed",
            category="Technical Setup",
            question="Is CHoCH confirmed on LTF?",
            help_text="Structure must break in your trade direction"
        ),
        ChecklistItem(
            id="entry_zone",
            category="Technical Setup",
            question="Is there a valid entry zone? (OB/FVG)",
            help_text="Unmitigated OB or unfilled FVG"
        ),
        ChecklistItem(
            id="correct_zone",
            category="Technical Setup",
            question="Is price in the correct zone?",
            help_text="Discount for longs, Premium for shorts"
        ),
        ChecklistItem(
            id="confluence",
            category="Technical Setup",
            question="Do you have 3+ confluence factors?",
            help_text="More confluence = higher probability"
        ),

        # Risk Check
        ChecklistItem(
            id="rr_minimum",
            category="Risk Check",
            question="Is R:R at least 1:2?",
            help_text="Never take trades below 1:2 R:R"
        ),
        ChecklistItem(
            id="position_size",
            category="Risk Check",
            question="Is position sized for 1% risk?",
            help_text="Max 1% of account per trade"
        ),
        ChecklistItem(
            id="daily_limit",
            category="Risk Check",
            question="Are you within daily loss limit?",
            help_text="Stop if down 3% for the day"
        ),

        # External Factors
        ChecklistItem(
            id="no_news",
            category="External Factors",
            question="No high-impact news in next 30 mins?",
            help_text="Check Forex Factory calendar"
        ),
        ChecklistItem(
            id="not_friday_close",
            category="External Factors",
            question="Not Friday afternoon? (after 16:00 UTC)",
            required=False,
            help_text="Avoid end-of-week position squaring"
        ),

        # Psychology
        ChecklistItem(
            id="not_revenge",
            category="Psychology",
            question="Are you NOT revenge trading?",
            help_text="Take a break after losses"
        ),
        ChecklistItem(
            id="not_fomo",
            category="Psychology",
            question="Are you NOT feeling FOMO?",
            help_text="Missed trades are okay"
        ),
        ChecklistItem(
            id="calm_state",
            category="Psychology",
            question="Are you calm and focused?",
            help_text="Don't trade when emotional/tired"
        ),
        ChecklistItem(
            id="fits_plan",
            category="Psychology",
            question="Does this trade fit your plan 100%?",
            help_text="If in doubt, stay out"
        ),
    ]

    def __init__(self):
        self.responses: Dict[str, bool] = {}
        self.notes: Dict[str, str] = {}
        self.start_time: Optional[datetime] = None
        self.completed = False

    def reset(self):
        """Reset checklist for new trade"""
        self.responses = {}
        self.notes = {}
        self.start_time = datetime.now()
        self.completed = False

    def get_items_by_category(self) -> Dict[str, List[ChecklistItem]]:
        """Get checklist items grouped by category"""
        categories = {}
        for item in self.ITEMS:
            if item.category not in categories:
                categories[item.category] = []
            categories[item.category].append(item)
        return categories

    def set_response(self, item_id: str, response: bool, note: str = ""):
        """Record response for a checklist item"""
        self.responses[item_id] = response
        if note:
            self.notes[item_id] = note

    def get_failed_items(self) -> List[ChecklistItem]:
        """Get items that failed (answered No)"""
        failed = []
        for item in self.ITEMS:
            if item.id in self.responses:
                if not self.responses[item.id] and item.required:
                    failed.append(item)
        return failed

    def get_missing_items(self) -> List[ChecklistItem]:
        """Get items not yet answered"""
        missing = []
        for item in self.ITEMS:
            if item.id not in self.responses:
                missing.append(item)
        return missing

    def is_complete(self) -> bool:
        """Check if all required items are answered"""
        for item in self.ITEMS:
            if item.required and item.id not in self.responses:
                return False
        return True

    def can_trade(self) -> Tuple[bool, List[str]]:
        """
        Check if trading is allowed based on checklist

        Returns: (can_trade, list_of_reasons_why_not)
        """
        if not self.is_complete():
            missing = self.get_missing_items()
            return False, [f"Incomplete: {item.question}" for item in missing[:3]]

        failed = self.get_failed_items()
        if failed:
            return False, [f"Failed: {item.question}" for item in failed]

        return True, []

    def run_interactive(self) -> bool:
        """
        Run interactive checklist in terminal

        Returns: True if trade approved, False otherwise
        """
        self.reset()

        print("\n" + "=" * 60)
        print(f"{'PRE-TRADE CHECKLIST':^60}")
        print("=" * 60)
        print("\nAnswer each question honestly. Type 'y' for Yes, 'n' for No.")
        print("Type 'q' to quit without trading.\n")

        categories = self.get_items_by_category()

        for category, items in categories.items():
            print(f"\n{'─' * 60}")
            print(f"📋 {category.upper()}")
            print(f"{'─' * 60}")

            for item in items:
                while True:
                    required_mark = "*" if item.required else ""
                    response = input(f"\n{required_mark}{item.question}\n  💡 {item.help_text}\n  [y/n]: ").strip().lower()

                    if response == 'q':
                        print("\n❌ Checklist aborted. No trade taken.")
                        return False
                    elif response == 'y':
                        self.set_response(item.id, True)
                        print("  ✅ Yes")
                        break
                    elif response == 'n':
                        self.set_response(item.id, False)
                        print("  ❌ No")
                        if item.required:
                            print(f"  ⚠️  This is a required item!")
                        break
                    else:
                        print("  Please enter 'y' or 'n'")

        # Final verdict
        can_trade, reasons = self.can_trade()

        print("\n" + "=" * 60)
        if can_trade:
            print("✅ CHECKLIST PASSED - Trade approved")
            print("=" * 60)
            self.completed = True
            return True
        else:
            print("🛑 CHECKLIST FAILED - Do NOT take this trade")
            print("-" * 60)
            for reason in reasons:
                print(f"  ❌ {reason}")
            print("=" * 60)
            return False

    def get_summary(self) -> Dict:
        """Get checklist summary for journaling"""
        return {
            'completed': self.completed,
            'responses': self.responses,
            'notes': self.notes,
            'passed': len(self.get_failed_items()) == 0,
            'failed_items': [item.id for item in self.get_failed_items()],
            'timestamp': self.start_time.isoformat() if self.start_time else None
        }

    def quick_check(self) -> Tuple[bool, List[str]]:
        """
        Quick automated check (non-interactive)
        Used by scanner before sending alerts
        """
        from ict import session_analyzer
        from dashboard.economic_calendar import economic_calendar

        issues = []

        # Check kill zone
        session_info = session_analyzer.get_session_summary()
        if not session_info['is_trading_time']:
            issues.append("Not in kill zone")

        if session_info['is_avoid_time']:
            issues.append(session_info['avoid_reason'])

        # Check news
        avoid_news, reason = economic_calendar.should_avoid_trading()
        if avoid_news:
            issues.append(reason)

        return len(issues) == 0, issues


# Singleton
pre_trade_checklist = PreTradeChecklist()
