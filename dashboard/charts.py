"""
Chart Visualization

Plot ICT concepts (OB, FVG, liquidity, structure) on interactive charts.
"""
import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Optional, Dict
import os

try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False

from config import Market, Timeframe
from data import fetcher
from ict import (
    market_structure,
    order_block_detector,
    fvg_detector,
    liquidity_detector,
    fibonacci_analyzer,
    Direction,
)


class ICTChartVisualizer:
    """
    Creates interactive charts with ICT concepts plotted
    """

    # Colors
    COLORS = {
        'bullish': '#26a69a',  # Green
        'bearish': '#ef5350',  # Red
        'bullish_ob': 'rgba(38, 166, 154, 0.3)',
        'bearish_ob': 'rgba(239, 83, 80, 0.3)',
        'bullish_fvg': 'rgba(38, 166, 154, 0.2)',
        'bearish_fvg': 'rgba(239, 83, 80, 0.2)',
        'liquidity': '#ffc107',  # Amber
        'swing_high': '#e91e63',  # Pink
        'swing_low': '#2196f3',  # Blue
        'equilibrium': '#9e9e9e',  # Gray
        'ote': 'rgba(156, 39, 176, 0.2)',  # Purple
    }

    def __init__(self):
        if not PLOTLY_AVAILABLE:
            print("Warning: Plotly not installed. Run: pip install plotly")

    def create_candlestick(self, df: pd.DataFrame, title: str = "") -> go.Figure:
        """Create base candlestick chart"""
        fig = go.Figure()

        # Candlesticks
        fig.add_trace(go.Candlestick(
            x=df.index,
            open=df['open'],
            high=df['high'],
            low=df['low'],
            close=df['close'],
            name='Price',
            increasing_line_color=self.COLORS['bullish'],
            decreasing_line_color=self.COLORS['bearish']
        ))

        fig.update_layout(
            title=title,
            yaxis_title='Price',
            xaxis_title='Time',
            template='plotly_dark',
            xaxis_rangeslider_visible=False,
            height=800
        )

        return fig

    def add_swing_points(self, fig: go.Figure, df: pd.DataFrame, swing_highs, swing_lows):
        """Add swing high and low markers"""
        # Swing Highs
        if swing_highs:
            sh_times = [df.index[sh.index] for sh in swing_highs if sh.index < len(df)]
            sh_prices = [sh.price for sh in swing_highs if sh.index < len(df)]

            fig.add_trace(go.Scatter(
                x=sh_times,
                y=sh_prices,
                mode='markers',
                marker=dict(symbol='triangle-down', size=12, color=self.COLORS['swing_high']),
                name='Swing Highs'
            ))

        # Swing Lows
        if swing_lows:
            sl_times = [df.index[sl.index] for sl in swing_lows if sl.index < len(df)]
            sl_prices = [sl.price for sl in swing_lows if sl.index < len(df)]

            fig.add_trace(go.Scatter(
                x=sl_times,
                y=sl_prices,
                mode='markers',
                marker=dict(symbol='triangle-up', size=12, color=self.COLORS['swing_low']),
                name='Swing Lows'
            ))

        return fig

    def add_order_blocks(self, fig: go.Figure, df: pd.DataFrame, order_blocks):
        """Add order block zones"""
        for ob in order_blocks:
            if ob.index >= len(df):
                continue

            color = self.COLORS['bullish_ob'] if ob.type == 'bullish' else self.COLORS['bearish_ob']
            start_time = df.index[ob.index]
            end_time = df.index[-1]  # Extend to current

            fig.add_shape(
                type="rect",
                x0=start_time,
                x1=end_time,
                y0=ob.zone_low,
                y1=ob.zone_high,
                fillcolor=color,
                line=dict(width=0),
                layer="below"
            )

            # Label
            fig.add_annotation(
                x=start_time,
                y=ob.zone_high,
                text=f"{ob.type.upper()} OB",
                showarrow=False,
                font=dict(size=10, color='white'),
                bgcolor=self.COLORS['bullish'] if ob.type == 'bullish' else self.COLORS['bearish']
            )

        return fig

    def add_fvgs(self, fig: go.Figure, df: pd.DataFrame, fvgs):
        """Add fair value gap zones"""
        for fvg in fvgs:
            if fvg.index >= len(df):
                continue

            color = self.COLORS['bullish_fvg'] if fvg.type == 'bullish' else self.COLORS['bearish_fvg']
            start_time = df.index[fvg.index]
            end_time = df.index[-1]

            fig.add_shape(
                type="rect",
                x0=start_time,
                x1=end_time,
                y0=fvg.gap_low,
                y1=fvg.gap_high,
                fillcolor=color,
                line=dict(width=1, dash='dot',
                         color=self.COLORS['bullish'] if fvg.type == 'bullish' else self.COLORS['bearish']),
                layer="below"
            )

        return fig

    def add_liquidity_levels(self, fig: go.Figure, df: pd.DataFrame, buy_side, sell_side):
        """Add liquidity level lines"""
        # Buy-side liquidity (equal highs)
        for level in buy_side:
            if level.index >= len(df):
                continue

            fig.add_hline(
                y=level.price,
                line=dict(color=self.COLORS['liquidity'], width=1, dash='dash'),
                annotation_text=f"BSL ({level.touch_count}x)",
                annotation_position="right"
            )

        # Sell-side liquidity (equal lows)
        for level in sell_side:
            if level.index >= len(df):
                continue

            fig.add_hline(
                y=level.price,
                line=dict(color=self.COLORS['liquidity'], width=1, dash='dash'),
                annotation_text=f"SSL ({level.touch_count}x)",
                annotation_position="right"
            )

        return fig

    def add_fibonacci(self, fig: go.Figure, fib_result: Dict):
        """Add Fibonacci/OTE zones"""
        if not fib_result.get('zone'):
            return fig

        zone = fib_result['zone']

        # Equilibrium line
        fig.add_hline(
            y=zone.equilibrium,
            line=dict(color=self.COLORS['equilibrium'], width=1),
            annotation_text="EQ (50%)",
            annotation_position="left"
        )

        # OTE zone
        fig.add_hrect(
            y0=zone.ote_low,
            y1=zone.ote_high,
            fillcolor=self.COLORS['ote'],
            line=dict(width=0),
            annotation_text="OTE Zone",
            layer="below"
        )

        return fig

    def create_full_analysis_chart(
        self,
        symbol: str,
        market: Market,
        timeframe: Timeframe = Timeframe.M15,
        limit: int = 200,
        save_path: Optional[str] = None
    ) -> Optional[go.Figure]:
        """
        Create complete chart with all ICT concepts plotted
        """
        if not PLOTLY_AVAILABLE:
            print("Plotly not available")
            return None

        # Fetch data
        df = fetcher.fetch(symbol, market, timeframe, limit)
        if df.empty:
            print(f"No data for {symbol}")
            return None

        # Run all analysis
        ms_result = market_structure.analyze(df)
        ob_result = order_block_detector.analyze(df)
        fvg_result = fvg_detector.analyze(df)
        liq_result = liquidity_detector.analyze(df)
        fib_result = fibonacci_analyzer.analyze_with_swings(
            df,
            ms_result['swing_highs'],
            ms_result['swing_lows'],
            ms_result['bias']
        )

        # Create chart
        bias_str = ms_result['bias'].value.upper()
        title = f"{symbol} - {timeframe.value} | Bias: {bias_str}"
        fig = self.create_candlestick(df, title)

        # Add ICT concepts
        fig = self.add_swing_points(fig, df, ms_result['swing_highs'], ms_result['swing_lows'])

        # Add active order blocks
        active_obs = ob_result['active_bullish'] + ob_result['active_bearish']
        fig = self.add_order_blocks(fig, df, active_obs[-5:])  # Last 5 OBs

        # Add active FVGs
        active_fvgs = fvg_result['active_bullish'] + fvg_result['active_bearish']
        fig = self.add_fvgs(fig, df, active_fvgs[-5:])  # Last 5 FVGs

        # Add liquidity
        fig = self.add_liquidity_levels(
            fig, df,
            liq_result['buy_side_levels'][-3:],
            liq_result['sell_side_levels'][-3:]
        )

        # Add Fibonacci
        fig = self.add_fibonacci(fig, fib_result)

        # Add bias annotation
        fig.add_annotation(
            x=df.index[-1],
            y=df['high'].max(),
            text=f"BIAS: {bias_str}",
            showarrow=False,
            font=dict(size=16, color='white'),
            bgcolor=self.COLORS['bullish'] if ms_result['bias'] == Direction.BULLISH else self.COLORS['bearish'],
            xanchor='right'
        )

        # Save if path provided
        if save_path:
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            fig.write_html(save_path)
            print(f"Chart saved to {save_path}")

        return fig

    def create_mtf_chart(
        self,
        symbol: str,
        market: Market,
        save_path: Optional[str] = None
    ) -> Optional[go.Figure]:
        """
        Create multi-timeframe chart (4H and 15M side by side)
        """
        if not PLOTLY_AVAILABLE:
            return None

        # Fetch data for both timeframes
        df_4h = fetcher.fetch(symbol, market, Timeframe.H4, 100)
        df_15m = fetcher.fetch(symbol, market, Timeframe.M15, 200)

        if df_4h.empty or df_15m.empty:
            print(f"No data for {symbol}")
            return None

        # Create subplots
        fig = make_subplots(
            rows=2, cols=1,
            row_heights=[0.5, 0.5],
            subplot_titles=[f"{symbol} - 4H (HTF Bias)", f"{symbol} - 15M (LTF Entry)"],
            vertical_spacing=0.1
        )

        # 4H Chart
        fig.add_trace(go.Candlestick(
            x=df_4h.index,
            open=df_4h['open'],
            high=df_4h['high'],
            low=df_4h['low'],
            close=df_4h['close'],
            name='4H',
            increasing_line_color=self.COLORS['bullish'],
            decreasing_line_color=self.COLORS['bearish']
        ), row=1, col=1)

        # 15M Chart
        fig.add_trace(go.Candlestick(
            x=df_15m.index,
            open=df_15m['open'],
            high=df_15m['high'],
            low=df_15m['low'],
            close=df_15m['close'],
            name='15M',
            increasing_line_color=self.COLORS['bullish'],
            decreasing_line_color=self.COLORS['bearish']
        ), row=2, col=1)

        # Analyze 4H for bias
        ms_4h = market_structure.analyze(df_4h)
        bias = ms_4h['bias'].value.upper()

        fig.update_layout(
            title=f"{symbol} Multi-Timeframe Analysis | HTF Bias: {bias}",
            template='plotly_dark',
            height=1000,
            xaxis_rangeslider_visible=False,
            xaxis2_rangeslider_visible=False
        )

        if save_path:
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            fig.write_html(save_path)
            print(f"MTF chart saved to {save_path}")

        return fig


# Singleton
chart_visualizer = ICTChartVisualizer()
