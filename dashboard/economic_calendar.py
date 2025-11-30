"""
Economic Calendar Integration

Fetches high-impact news events to avoid trading during volatility.
"""
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from dataclasses import dataclass
import os

# Use free APIs for economic calendar
# Options: ForexFactory (scrape), Investing.com API, FCS API


@dataclass
class NewsEvent:
    time: str  # UTC time
    currency: str
    event: str
    impact: str  # 'high', 'medium', 'low'
    forecast: str
    previous: str
    actual: Optional[str] = None


class EconomicCalendar:
    """
    Economic calendar for tracking high-impact news events
    """

    # High impact events to always watch
    HIGH_IMPACT_EVENTS = [
        "Non-Farm Payroll",
        "NFP",
        "FOMC",
        "Interest Rate Decision",
        "Fed Chair",
        "Powell",
        "ECB",
        "BOE",
        "CPI",
        "GDP",
        "Unemployment",
        "Retail Sales",
        "PMI",
    ]

    # Currencies we care about
    CURRENCIES = ["USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF"]

    def __init__(self):
        self.cache = {}
        self.cache_time = None

    def _fetch_from_fcs_api(self, api_key: str) -> List[Dict]:
        """Fetch from FCS API (free tier available)"""
        try:
            url = f"https://fcsapi.com/api-v3/forex/economy_cal"
            params = {
                'access_key': api_key,
                'from': datetime.now().strftime('%Y-%m-%d'),
                'to': (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
            }
            response = requests.get(url, params=params, timeout=10)
            if response.status_code == 200:
                return response.json().get('response', [])
        except Exception as e:
            print(f"FCS API error: {e}")
        return []

    def _is_high_impact(self, event_name: str) -> bool:
        """Check if event is high impact"""
        event_lower = event_name.lower()
        for high_impact in self.HIGH_IMPACT_EVENTS:
            if high_impact.lower() in event_lower:
                return True
        return False

    def get_todays_events(self) -> List[NewsEvent]:
        """Get today's economic events"""
        # Check cache (refresh every hour)
        if self.cache_time and (datetime.now() - self.cache_time).seconds < 3600:
            return self.cache.get('events', [])

        events = []

        # Try FCS API if key is set
        api_key = os.getenv('FCS_API_KEY', '')
        if api_key:
            raw_events = self._fetch_from_fcs_api(api_key)
            for e in raw_events:
                if e.get('country') in self.CURRENCIES:
                    events.append(NewsEvent(
                        time=e.get('date', ''),
                        currency=e.get('country', ''),
                        event=e.get('title', ''),
                        impact=e.get('impact', 'low'),
                        forecast=e.get('forecast', ''),
                        previous=e.get('previous', ''),
                        actual=e.get('actual')
                    ))

        # Cache results
        self.cache['events'] = events
        self.cache_time = datetime.now()

        return events

    def get_high_impact_events(self) -> List[NewsEvent]:
        """Get only high impact events"""
        all_events = self.get_todays_events()
        return [e for e in all_events if e.impact == 'high' or self._is_high_impact(e.event)]

    def get_upcoming_events(self, hours: int = 2) -> List[NewsEvent]:
        """Get events in the next N hours"""
        events = self.get_high_impact_events()
        now = datetime.now()

        upcoming = []
        for event in events:
            try:
                event_time = datetime.strptime(event.time, '%Y-%m-%d %H:%M:%S')
                if now <= event_time <= now + timedelta(hours=hours):
                    upcoming.append(event)
            except:
                pass

        return upcoming

    def should_avoid_trading(self, currency: str = None) -> tuple:
        """
        Check if trading should be avoided due to upcoming news

        Returns: (should_avoid, reason)
        """
        upcoming = self.get_upcoming_events(hours=1)

        if not upcoming:
            return False, ""

        if currency:
            # Check for specific currency
            relevant = [e for e in upcoming if e.currency == currency or e.currency == 'USD']
            if relevant:
                event = relevant[0]
                return True, f"{event.currency} {event.event} in next hour"
        else:
            # Any high impact event
            event = upcoming[0]
            return True, f"{event.currency} {event.event} in next hour"

        return False, ""

    def print_calendar(self):
        """Print today's economic calendar"""
        events = self.get_high_impact_events()

        print("\n" + "=" * 60)
        print(f"{'ECONOMIC CALENDAR':^60}")
        print(f"{'High Impact Events':^60}")
        print("=" * 60)

        if not events:
            print("\n  No high impact events today (or API not configured)")
            print("  Set FCS_API_KEY env variable for live data")
            print("  Or check: https://www.forexfactory.com/calendar")
        else:
            for event in events:
                impact_emoji = "🔴" if event.impact == 'high' else "🟡"
                print(f"\n{impact_emoji} {event.time} UTC")
                print(f"   {event.currency} - {event.event}")
                if event.forecast:
                    print(f"   Forecast: {event.forecast} | Previous: {event.previous}")

        print("\n" + "=" * 60)

        # Static reminder of major events
        print("\n📌 ALWAYS CHECK MANUALLY:")
        print("   - FOMC meetings (8 per year)")
        print("   - NFP (first Friday of month)")
        print("   - CPI releases")
        print("   - Central bank speeches")
        print("\n   🔗 https://www.forexfactory.com/calendar")
        print("=" * 60 + "\n")


# Singleton
economic_calendar = EconomicCalendar()
