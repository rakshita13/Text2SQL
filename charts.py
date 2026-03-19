"""
Professional Dashboard Chart Generator
Complete chart generation module for Text2SQL API with dashboard-quality visualizations
"""

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import numpy as np
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import logging

# Configure logging
logger = logging.getLogger(__name__)

class DashboardChartGenerator:
    """Professional dashboard chart generator with multiple chart types"""
    
    def __init__(self):
        # Professional color palette (Google Material Design inspired)
        self.colors = {
            'primary': '#4285F4',      # Blue
            'secondary': '#34A853',    # Green  
            'accent': '#EA4335',       # Red
            'warning': '#FBBC04',      # Yellow
            'info': '#9AA0A6',         # Gray
            'success': '#137333',      # Dark Green
            'purple': '#9C27B0',       # Purple
            'orange': '#FF6D01',       # Orange
            'gradient': ['#4285F4', '#34A853', '#EA4335', '#FBBC04', '#9AA0A6', '#FF6D01', '#9C27B0', '#795548']
        }
        
        # Professional layout template
        self.layout_template = {
            'font': {'family': 'Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif', 'size': 12},
            'plot_bgcolor': 'white',
            'paper_bgcolor': 'white',
            'margin': {'l': 60, 'r': 60, 't': 80, 'b': 60},
            'showlegend': True,
            'legend': {'orientation': 'h', 'yanchor': 'bottom', 'y': -0.2, 'xanchor': 'center', 'x': 0.5},
            'hovermode': 'closest'
        }
    
    def analyze_query_intent(self, query: str) -> str:
        """Determine user intent from natural language query"""
        if not query:
            return 'general'
            
        query_lower = query.lower()
        
        # Trend analysis keywords
        if any(word in query_lower for word in ['trend', 'over time', 'growth', 'monthly', 'daily', 'weekly', 'yearly', 'timeline', 'progression']):
            return 'trend'
        
        # Comparison keywords  
        elif any(word in query_lower for word in ['compare', 'vs', 'versus', 'against', 'comparison', 'difference', 'between']):
            return 'comparison'
        
        # Distribution keywords
        elif any(word in query_lower for word in ['distribution', 'breakdown', 'share', 'percentage', 'proportion', 'split', 'composition']):
            return 'distribution'
        
        # Performance/KPI keywords
        elif any(word in query_lower for word in ['performance', 'kpi', 'metric', 'target', 'goal', 'achievement', 'score']):
            return 'performance'
        
        # Ranking keywords
        elif any(word in query_lower for word in ['top', 'bottom', 'highest', 'lowest', 'best', 'worst', 'rank', 'leading', 'largest', 'smallest']):
            return 'ranking'
        
        # Correlation keywords
        elif any(word in query_lower for word in ['correlation', 'relationship', 'scatter', 'plot', 'relationship between']):
            return 'correlation'
        
        else:
            return 'general'
    
    def is_date_like(self, value: str) -> bool:
        """Check if string looks like a date"""
        if pd.isna(value) or value is None:
            return False
            
        value_str = str(value).lower().strip()
        
        # Date patterns to match
        date_patterns = [
            r'\d{4}-\d{2}-\d{2}',  # YYYY-MM-DD
            r'\d{2}/\d{2}/\d{4}',  # MM/DD/YYYY
            r'\d{1,2}/\d{1,2}/\d{2,4}',  # M/D/YY or MM/DD/YYYY
            r'(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)',  # Month names
            r'(q[1-4]|quarter\s*[1-4])',  # Quarters
            r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)',  # Days
            r'\d{4}',  # Just year
            r'(january|february|march|april|may|june|july|august|september|october|november|december)',  # Full month names
        ]
        
        return any(re.search(pattern, value_str) for pattern in date_patterns)
    
    def detect_date_columns(self, df: pd.DataFrame) -> List[str]:
        """Detect columns that contain date-like data"""
        date_cols = []
        
        for col in df.columns:
            if df[col].dtype == 'object' or df[col].dtype == 'string':
                # Sample first 5 non-null values
                sample_vals = df[col].dropna().head(5)
                if len(sample_vals) > 0:
                    # Check if majority of sample values look like dates
                    date_count = sum(1 for val in sample_vals if self.is_date_like(str(val)))
                    if date_count >= len(sample_vals) * 0.6:  # 60% threshold
                        date_cols.append(col)
        
        return date_cols
    
    def analyze_data_structure(self, data: List[Dict], query: str = "") -> Dict:
        """Analyze data structure and determine optimal visualization"""
        if not data:
            return {'type': 'empty', 'context': 'no_data'}
        
        df = pd.DataFrame(data)
        
        # Column type analysis
        numeric_cols = df.select_dtypes(include=['number', 'int64', 'float64']).columns.tolist()
        text_cols = df.select_dtypes(include=['object', 'string']).columns.tolist()
        date_cols = self.detect_date_columns(df)
        
        # Query intent analysis
        intent = self.analyze_query_intent(query)
        
        # Data characteristics
        row_count = len(df)
        has_time_series = len(date_cols) > 0 or row_count > 5
        has_categories = len(text_cols) > 0
        has_multiple_metrics = len(numeric_cols) > 1
        
        return {
            'row_count': row_count,
            'numeric_cols': numeric_cols,
            'text_cols': text_cols,
            'date_cols': date_cols,
            'intent': intent,
            'has_time_series': has_time_series,
            'has_categories': has_categories,
            'has_multiple_metrics': has_multiple_metrics,
            'optimal_chart': self._determine_optimal_chart(intent, numeric_cols, text_cols, date_cols, row_count)
        }
    
    def _determine_optimal_chart(self, intent: str, numeric_cols: List[str], text_cols: List[str], 
                                date_cols: List[str], row_count: int) -> str:
        """Determine the optimal chart type based on data analysis"""
        
        # Priority-based chart selection
        if intent == 'trend' and (date_cols or row_count > 5) and numeric_cols:
            return 'trend_area'
        elif intent == 'distribution' and text_cols and numeric_cols and row_count <= 20:
            return 'enhanced_pie'
        elif intent == 'comparison' and len(numeric_cols) >= 2:
            return 'comparison_combo'
        elif intent == 'performance' and numeric_cols:
            return 'performance_gauge'
        elif intent == 'ranking' and text_cols and numeric_cols:
            return 'professional_bar'
        elif intent == 'correlation' and len(numeric_cols) >= 2:
            return 'correlation_scatter'
        elif text_cols and numeric_cols and row_count <= 50:
            return 'professional_bar'
        elif len(numeric_cols) >= 2:
            return 'correlation_scatter'
        elif text_cols and numeric_cols:
            return 'professional_bar' if row_count <= 20 else 'enhanced_table'
        else:
            return 'enhanced_table'
    
    def create_professional_bar_chart(self, data: List[Dict], title: str = "", context: Dict = None) -> str:
        """Create professional bar chart like Sales Performance dashboard"""
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        text_cols = df.select_dtypes(include=['object', 'string']).columns.tolist()
        
        if not text_cols or not numeric_cols:
            return self.create_enhanced_table(data, title)
        
        # Limit data for better visualization (top 15 items)
        plot_df = df.head(15) if len(df) > 15 else df
        
        # Sort by first numeric column for better presentation
        plot_df = plot_df.sort_values(by=numeric_cols[0], ascending=False)
        
        fig = go.Figure()
        
        # Add primary bars
        fig.add_trace(go.Bar(
            x=plot_df[text_cols[0]],
            y=plot_df[numeric_cols[0]],
            name=numeric_cols[0].replace('_', ' ').title(),
            marker=dict(
                color=self.colors['primary'],
                line=dict(color='#1a73e8', width=1)
            ),
            hovertemplate='<b>%{x}</b><br>' + f'{numeric_cols[0]}: %{y:,.0f}<extra></extra>',
            text=plot_df[numeric_cols[0]],
            texttemplate='%{text:,.0f}',
            textposition='outside' if len(plot_df) <= 10 else 'none'
        ))
        
        # Add second metric if available
        if len(numeric_cols) > 1:
            fig.add_trace(go.Bar(
                x=plot_df[text_cols[0]],
                y=plot_df[numeric_cols[1]],
                name=numeric_cols[1].replace('_', ' ').title(),
                marker=dict(
                    color=self.colors['secondary'],
                    line=dict(color='#137333', width=1)
                ),
                hovertemplate='<b>%{x}</b><br>' + f'{numeric_cols[1]}: %{y:,.0f}<extra></extra>'
            ))
        
        # Professional layout
        fig.update_layout(
            title=dict(
                text=title or f'{numeric_cols[0].replace("_", " ").title()} by {text_cols[0].replace("_", " ").title()}',
                x=0.02,
                font=dict(size=18, color='#202124', family='Inter, sans-serif'),
                pad=dict(t=20)
            ),
            xaxis=dict(
                title='',
                tickangle=-45 if len(plot_df) > 5 else 0,
                gridcolor='#f1f3f4',
                tickfont=dict(size=11, color='#5f6368'),
                categoryorder='total descending' if len(numeric_cols) == 1 else 'trace'
            ),
            yaxis=dict(
                title='',
                gridcolor='#f1f3f4',
                tickfont=dict(size=11, color='#5f6368'),
                tickformat=',.0f',
                zeroline=True,
                zerolinecolor='#e0e0e0'
            ),
            plot_bgcolor='white',
            paper_bgcolor='white',
            font=dict(family='Inter, sans-serif'),
            margin=dict(l=60, r=60, t=100, b=120),
            height=450,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=-0.25,
                xanchor="center",
                x=0.5,
                font=dict(size=11)
            ),
            hovermode='x unified',
            bargap=0.2
        )
        
        return fig.to_html(include_plotlyjs=True, config={'displayModeBar': False, 'responsive': True})
    
    def create_trend_area_chart(self, data: List[Dict], title: str = "", context: Dict = None) -> str:
        """Create trend area chart like User Growth Trend"""
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        text_cols = df.select_dtypes(include=['object', 'string']).columns.tolist()
        date_cols = context.get('date_cols', []) if context else []
        
        if not numeric_cols:
            return self.create_enhanced_table(data, title)
        
        # Determine x-axis (prefer date columns, then text, then index)
        if date_cols:
            x_col = date_cols[0]
            x_data = df[x_col]
        elif text_cols:
            x_col = text_cols[0]
            x_data = df[x_col]
        else:
            x_col = 'Index'
            x_data = list(range(1, len(df) + 1))
        
        y_col = numeric_cols[0]
        
        fig = go.Figure()
        
        # Add area chart with gradient fill
        fig.add_trace(go.Scatter(
            x=x_data,
            y=df[y_col],
            fill='tozeroy',
            mode='lines+markers',
            name=y_col.replace('_', ' ').title(),
            line=dict(color=self.colors['primary'], width=3, shape='spline'),
            fillcolor='rgba(66, 133, 244, 0.1)',
            marker=dict(
                size=8, 
                color=self.colors['primary'], 
                line=dict(color='white', width=2),
                symbol='circle'
            ),
            hovertemplate='<b>%{x}</b><br>' + f'{y_col}: %{y:,.0f}<extra></extra>'
        ))
        
        # Add trend line if enough data points
        if len(df) >= 4:
            try:
                # Calculate trend line
                x_numeric = np.arange(len(df))
                z = np.polyfit(x_numeric, df[y_col], 1)
                trend_line = np.poly1d(z)
                
                fig.add_trace(go.Scatter(
                    x=x_data,
                    y=trend_line(x_numeric),
                    mode='lines',
                    name='Trend',
                    line=dict(color=self.colors['accent'], width=2, dash='dash'),
                    hoverinfo='skip',
                    showlegend=True
                ))
            except:
                pass  # Skip trend line if calculation fails
        
        # Add annotations for min/max if reasonable number of points
        if 5 <= len(df) <= 20:
            max_idx = df[y_col].idxmax()
            min_idx = df[y_col].idxmin()
            
            fig.add_annotation(
                x=x_data.iloc[max_idx] if hasattr(x_data, 'iloc') else x_data[max_idx],
                y=df[y_col].iloc[max_idx],
                text=f"Peak: {df[y_col].iloc[max_idx]:,.0f}",
                showarrow=True,
                arrowhead=2,
                arrowcolor=self.colors['success'],
                bgcolor="rgba(255,255,255,0.8)",
                bordercolor=self.colors['success'],
                borderwidth=1
            )
        
        fig.update_layout(
            title=dict(
                text=title or f'{y_col.replace("_", " ").title()} Trend Over Time',
                x=0.02,
                font=dict(size=18, color='#202124', family='Inter, sans-serif')
            ),
            xaxis=dict(
                title='',
                gridcolor='#f1f3f4',
                tickfont=dict(size=11, color='#5f6368'),
                tickangle=-45 if len(df) > 10 else 0
            ),
            yaxis=dict(
                title='',
                gridcolor='#f1f3f4',
                tickfont=dict(size=11, color='#5f6368'),
                tickformat=',.0f'
            ),
            plot_bgcolor='white',
            paper_bgcolor='white',
            font=dict(family='Inter, sans-serif'),
            margin=dict(l=60, r=60, t=80, b=80),
            height=400,
            showlegend=len(df) >= 4,  # Show legend only if trend line exists
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=-0.2,
                xanchor="center",
                x=0.5
            ),
            hovermode='x'
        )
        
        return fig.to_html(include_plotlyjs=True, config={'displayModeBar': False, 'responsive': True})
    
    def create_enhanced_pie_chart(self, data: List[Dict], title: str = "", context: Dict = None) -> str:
        """Create enhanced donut pie chart like Category Distribution"""
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        text_cols = df.select_dtypes(include=['object', 'string']).columns.tolist()
        
        if not text_cols or not numeric_cols:
            return self.create_enhanced_table(data, title)
        
        # Limit to top 8 categories and group others
        if len(df) > 8:
            top_df = df.nlargest(7, numeric_cols[0])
            others_sum = df.nsmallest(len(df) - 7, numeric_cols[0])[numeric_cols[0]].sum()
            if others_sum > 0:
                others_row = {text_cols[0]: 'Others', numeric_cols[0]: others_sum}
                plot_df = pd.concat([top_df, pd.DataFrame([others_row])], ignore_index=True)
            else:
                plot_df = top_df
        else:
            plot_df = df.copy()
        
        # Calculate percentages
        total = plot_df[numeric_cols[0]].sum()
        plot_df['percentage'] = (plot_df[numeric_cols[0]] / total * 100).round(1)
        
        fig = go.Figure()
        
        # Create donut pie chart
        fig.add_trace(go.Pie(
            labels=plot_df[text_cols[0]],
            values=plot_df[numeric_cols[0]],
            hole=0.5,  # Donut style
            marker=dict(
                colors=self.colors['gradient'][:len(plot_df)],
                line=dict(color='white', width=3)
            ),
            textinfo='label+percent',
            textposition='outside',
            textfont=dict(size=12, color='#202124', family='Inter, sans-serif'),
            hovertemplate='<b>%{label}</b><br>' + 
                         f'Value: %{{value:,.0f}}<br>' +
                         'Percentage: %{percent}<br>' +
                         '<extra></extra>',
            pull=[0.05 if i == 0 else 0 for i in range(len(plot_df))]  # Slightly pull out largest slice
        ))
        
        # Add center annotation for donut
        fig.add_annotation(
            text=f'<b>Total</b><br><span style="font-size:16px">{total:,.0f}</span>',
            x=0.5, y=0.5,
            font=dict(size=14, color='#202124', family='Inter, sans-serif'),
            showarrow=False,
            align='center'
        )
        
        fig.update_layout(
            title=dict(
                text=title or f'{text_cols[0].replace("_", " ").title()} Distribution',
                x=0.02,
                font=dict(size=18, color='#202124', family='Inter, sans-serif')
            ),
            plot_bgcolor='white',
            paper_bgcolor='white',
            font=dict(family='Inter, sans-serif'),
            margin=dict(l=60, r=60, t=80, b=60),
            height=500,
            showlegend=True,
            legend=dict(
                orientation="v",
                yanchor="middle",
                y=0.5,
                xanchor="left",
                x=1.02,
                font=dict(size=11)
            )
        )
        
        return fig.to_html(include_plotlyjs=True, config={'displayModeBar': False, 'responsive': True})
    
    def create_comparison_combo_chart(self, data: List[Dict], title: str = "", context: Dict = None) -> str:
        """Create combo chart for revenue vs target comparison"""
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        text_cols = df.select_dtypes(include=['object', 'string']).columns.tolist()
        
        if len(numeric_cols) < 2:
            return self.create_professional_bar_chart(data, title, context)
        
        x_col = text_cols[0] if text_cols else list(range(len(df)))
        x_data = df[x_col] if text_cols else list(range(1, len(df) + 1))
        
        fig = go.Figure()
        
        # Add first metric as bars
        fig.add_trace(go.Bar(
            x=x_data,
            y=df[numeric_cols[0]],
            name=numeric_cols[0].replace('_', ' ').title(),
            marker=dict(color=self.colors['primary'], opacity=0.8),
            yaxis='y',
            hovertemplate='<b>%{x}</b><br>' + f'{numeric_cols[0]}: %{y:,.0f}<extra></extra>'
        ))
        
        # Add second metric as line with markers
        fig.add_trace(go.Scatter(
            x=x_data,
            y=df[numeric_cols[1]],
            mode='lines+markers',
            name=numeric_cols[1].replace('_', ' ').title(),
            line=dict(color=self.colors['secondary'], width=4),
            marker=dict(size=10, color=self.colors['secondary'], line=dict(color='white', width=2)),
            yaxis='y2',
            hovertemplate='<b>%{x}</b><br>' + f'{numeric_cols[1]}: %{y:,.0f}<extra></extra>'
        ))
        
        # Add third metric if available
        if len(numeric_cols) > 2:
            fig.add_trace(go.Scatter(
                x=x_data,
                y=df[numeric_cols[2]],
                mode='lines+markers',
                name=numeric_cols[2].replace('_', ' ').title(),
                line=dict(color=self.colors['accent'], width=3, dash='dot'),
                marker=dict(size=8, color=self.colors['accent']),
                yaxis='y2',
                hovertemplate='<b>%{x}</b><br>' + f'{numeric_cols[2]}: %{y:,.0f}<extra></extra>'
            ))
        
        fig.update_layout(
            title=dict(
                text=title or f'Performance Comparison: {numeric_cols[0].replace("_", " ").title()} vs {numeric_cols[1].replace("_", " ").title()}',
                x=0.02,
                font=dict(size=18, color='#202124', family='Inter, sans-serif')
            ),
            xaxis=dict(
                title='',
                gridcolor='#f1f3f4',
                tickfont=dict(size=11, color='#5f6368'),
                tickangle=-45 if len(df) > 8 else 0
            ),
            yaxis=dict(
                title=numeric_cols[0].replace('_', ' ').title(),
                side='left',
                gridcolor='#f1f3f4',
                tickfont=dict(size=11, color='#5f6368'),
                tickformat=',.0f',
                titlefont=dict(color=self.colors['primary'])
            ),
            yaxis2=dict(
                title=numeric_cols[1].replace('_', ' ').title(),
                side='right',
                overlaying='y',
                tickfont=dict(size=11, color='#5f6368'),
                tickformat=',.0f',
                titlefont=dict(color=self.colors['secondary'])
            ),
            plot_bgcolor='white',
            paper_bgcolor='white',
            font=dict(family='Inter, sans-serif'),
            margin=dict(l=80, r=80, t=80, b=80),
            height=450,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=-0.25,
                xanchor="center",
                x=0.5
            ),
            hovermode='x unified'
        )
        
        return fig.to_html(include_plotlyjs=True, config={'displayModeBar': False, 'responsive': True})
    
    def create_correlation_scatter(self, data: List[Dict], title: str = "", context: Dict = None) -> str:
        """Create correlation scatter plot"""
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        
        if len(numeric_cols) < 2:
            return self.create_enhanced_table(data, title)
        
        x_col, y_col = numeric_cols[0], numeric_cols[1]
        
        fig = go.Figure()
        
        # Add scatter points
        fig.add_trace(go.Scatter(
            x=df[x_col],
            y=df[y_col],
            mode='markers',
            name='Data Points',
            marker=dict(
                size=12,
                color=self.colors['primary'],
                opacity=0.7,
                line=dict(color='white', width=1)
            ),
            hovertemplate='<b>Point</b><br>' +
                         f'{x_col}: %{{x:,.2f}}<br>' +
                         f'{y_col}: %{{y:,.2f}}<extra></extra>'
        ))
        
        # Add trend line
        try:
            z = np.polyfit(df[x_col], df[y_col], 1)
            trend_line = np.poly1d(z)
            x_trend = np.linspace(df[x_col].min(), df[x_col].max(), 100)
            
            fig.add_trace(go.Scatter(
                x=x_trend,
                y=trend_line(x_trend),
                mode='lines',
                name='Trend Line',
                line=dict(color=self.colors['accent'], width=3, dash='dash'),
                hoverinfo='skip'
            ))
            
            # Calculate correlation
            correlation = np.corrcoef(df[x_col], df[y_col])[0, 1]
            
            # Add correlation annotation
            fig.add_annotation(
                text=f'Correlation: {correlation:.3f}',
                xref="paper", yref="paper",
                x=0.02, y=0.98,
                bgcolor="rgba(255,255,255,0.8)",
                bordercolor=self.colors['info'],
                borderwidth=1,
                font=dict(size=12, color='#202124')
            )
            
        except:
            pass  # Skip trend line if calculation fails
        
        fig.update_layout(
            title=dict(
                text=title or f'{y_col.replace("_", " ").title()} vs {x_col.replace("_", " ").title()}',
                x=0.02,
                font=dict(size=18, color='#202124', family='Inter, sans-serif')
            ),
            xaxis=dict(
                title=x_col.replace('_', ' ').title(),
                gridcolor='#f1f3f4',
                tickfont=dict(size=11, color='#5f6368'),
                tickformat=',.0f'
            ),
            yaxis=dict(
                title=y_col.replace('_', ' ').title(),
                gridcolor='#f1f3f4',
                tickfont=dict(size=11, color='#5f6368'),
                tickformat=',.0f'
            ),
            plot_bgcolor='white',
            paper_bgcolor='white',
            font=dict(family='Inter, sans-serif'),
            margin=dict(l=80, r=60, t=80, b=80),
            height=450,
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=-0.2,
                xanchor="center",
                x=0.5
            )
        )
        
        return fig.to_html(include_plotlyjs=True, config={'displayModeBar': False, 'responsive': True})
    
    def create_performance_gauge(self, data: List[Dict], title: str = "", context: Dict = None) -> str:
        """Create performance gauge chart for KPIs"""
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        
        if not numeric_cols:
            return self.create_enhanced_table(data, title)
        
        # Use first numeric column as main metric
        main_metric = df[numeric_cols[0]].iloc[0] if len(df) > 0 else 0
        
        # Try to determine target (look for target/goal columns or use max as target)
        target = None
        target_cols = [col for col in numeric_cols if any(word in col.lower() for word in ['target', 'goal', 'budget', 'plan'])]
        
        if target_cols:
            target = df[target_cols[0]].iloc[0]
        elif len(numeric_cols) > 1:
            target = df[numeric_cols[1]].iloc[0]
        else:
            target = main_metric * 1.2  # Default to 120% of actual as target
        
        # Calculate percentage
        percentage = (main_metric / target * 100) if target > 0 else 0
        
        fig = go.Figure()
        
        # Create gauge
        fig.add_trace(go.Indicator(
            mode="gauge+number+delta",
            value=percentage,
            domain={'x': [0, 1], 'y': [0, 1]},
            title={'text': f"{numeric_cols[0].replace('_', ' ').title()} Performance", 'font': {'size': 16}},
            delta={'reference': 100, 'increasing': {'color': self.colors['success']}, 'decreasing': {'color': self.colors['accent']}},
            gauge={
                'axis': {'range': [None, 150], 'tickwidth': 1, 'tickcolor': "#5f6368"},
                'bar': {'color': self.colors['primary']},
                'bgcolor': "white",
                'borderwidth': 2,
                'bordercolor': "#e0e0e0",
                'steps': [
                    {'range': [0, 50], 'color': '#ffebee'},
                    {'range': [50, 80], 'color': '#fff3e0'},
                    {'range': [80, 100], 'color': '#e8f5e8'},
                    {'range': [100, 150], 'color': '#e3f2fd'}
                ],
                'threshold': {
                    'line': {'color': self.colors['accent'], 'width': 4},
                    'thickness': 0.75,
                    'value': 100
                }
            }
        ))
        
        # Add actual vs target annotation
        fig.add_annotation(
            text=f'<b>Actual:</b> {main_metric:,.0f}<br><b>Target:</b> {target:,.0f}',
            xref="paper", yref="paper",
            x=0.5, y=0.1,
            font=dict(size=12, color='#202124'),
            align='center',
            showarrow=False
        )
        
        fig.update_layout(
            title=dict(
                text=title or 'Performance Dashboard',
                x=0.02,
                font=dict(size=18, color='#202124', family='Inter, sans-serif')
            ),
            paper_bgcolor='white',
            font=dict(family='Inter, sans-serif'),
            margin=dict(l=60, r=60, t=80, b=60),
            height=400
        )
        
        return fig.to_html(include_plotlyjs=True, config={'displayModeBar': False, 'responsive': True})
    
    def create_enhanced_table(self, data: List[Dict], title: str = "") -> str:
        """Create enhanced table with professional styling"""
        df = pd.DataFrame(data)
        display_df = df.head(100)  # Limit to first 100 rows
        
        # Format numeric columns
        for col in display_df.select_dtypes(include=['number']).columns:
            if display_df[col].dtype in ['int64', 'int32']:
                display_df[col] = display_df[col].apply(lambda x: f'{x:,}' if pd.notna(x) else '')
            else:
                display_df[col] = display_df[col].apply(lambda x: f'{x:,.2f}' if pd.notna(x) else '')
        
        fig = go.Figure()
        
        # Create styled table
        fig.add_trace(go.Table(
            header=dict(
                values=[f'<b>{col.replace("_", " ").title()}</b>' for col in display_df.columns],
                fill_color='#f8f9fa',
                line_color='#dee2e6',
                align='left',
                font=dict(color='#202124', size=13, family='Inter, sans-serif'),
                height=45
            ),
            cells=dict(
                values=[display_df[col].tolist() for col in display_df.columns],
                fill_color=[['white', '#f8f9fa'] * len(display_df)],  # Alternating row colors
                line_color='#dee2e6',
                align='left',
                font=dict(color='#5f6368', size=12, family='Inter, sans-serif'),
                height=40
            )
        ))
        
        fig.update_layout(
            title=dict(
                text=title or f'Data Table ({len(df)} rows)',
                x=0.02,
                font=dict(size=18, color='#202124', family='Inter, sans-serif')
            ),
            margin=dict(l=20, r=20, t=80, b=20),
            height=min(700, len(display_df) * 45 + 150),
            font=dict(family='Inter, sans-serif'),
            paper_bgcolor='white'
        )
        
        # Add summary stats if numeric data
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        if numeric_cols and len(df) > 1:
            summary_text = f"Showing {len(display_df)} of {len(df)} rows"
            if len(numeric_cols) <= 3:
                for col in numeric_cols[:3]:
                    avg_val = df[col].mean()
                    summary_text += f" | {col}: Avg {avg_val:,.1f}"
            
            fig.add_annotation(
                text=summary_text,
                xref="paper", yref="paper",
                x=0.5, y=-0.05,
                font=dict(size=11, color='#5f6368'),
                align='center',
                showarrow=False
            )
        
        return fig.to_html(include_plotlyjs=True, config={'displayModeBar': False, 'responsive': True})
    
    def create_kpi_card(self, data: List[Dict], title: str = "", context: Dict = None) -> str:
        """Create KPI card style visualization"""
        df = pd.DataFrame(data)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        
        if not numeric_cols or len(df) == 0:
            return self.create_enhanced_table(data, title)
        
        # Create multiple KPI cards if multiple metrics
        metrics = []
        for col in numeric_cols[:4]:  # Max 4 KPIs
            value = df[col].iloc[0] if len(df) > 0 else 0
            metrics.append({'name': col.replace('_', ' ').title(), 'value': value})
        
        # Calculate layout
        cols = min(len(metrics), 2)
        rows = (len(metrics) + 1) // 2
        
        fig = make_subplots(
            rows=rows, cols=cols,
            subplot_titles=[m['name'] for m in metrics],
            specs=[[{"type": "indicator"} for _ in range(cols)] for _ in range(rows)]
        )
        
        for i, metric in enumerate(metrics):
            row = (i // cols) + 1
            col = (i % cols) + 1
            
            fig.add_trace(
                go.Indicator(
                    mode="number",
                    value=metric['value'],
                    number={'font': {'size': 36, 'color': self.colors['primary']}},
                    title={'text': metric['name'], 'font': {'size': 14}},
                ),
                row=row, col=col
            )
        
        fig.update_layout(
            title=dict(
                text=title or 'Key Performance Indicators',
                x=0.02,
                font=dict(size=18, color='#202124', family='Inter, sans-serif')
            ),
            paper_bgcolor='white',
            font=dict(family='Inter, sans-serif'),
            margin=dict(l=60, r=60, t=100, b=60),
            height=300 * rows
        )
        
        return fig.to_html(include_plotlyjs=True, config={'displayModeBar': False, 'responsive': True})

# Main interface functions
def determine_chart_type(data: List[Dict], query: str = "") -> str:
    """Determine optimal chart type based on data and query"""
    generator = DashboardChartGenerator()
    context = generator.analyze_data_structure(data, query)
    return context['optimal_chart']

def create_chart(data: List[Dict], chart_type: str = "auto", query: str = "", title: str = "") -> str:
    """Main chart creation function"""
    try:
        if not data:
            return "<div style='padding:40px;text-align:center;color:#5f6368;font-family:Inter,sans-serif;font-size:16px;'>📊 No data available for visualization</div>"
        
        generator = DashboardChartGenerator()
        context = generator.analyze_data_structure(data, query)
        
        # Auto-determine chart type if needed
        if chart_type == "auto":
            chart_type = context['optimal_chart']
        
        # Create appropriate chart
        if chart_type == "professional_bar" or chart_type == "bar":
            return generator.create_professional_bar_chart(data, title, context)
        elif chart_type == "trend_area" or chart_type == "line" or chart_type == "area":
            return generator.create_trend_area_chart(data, title, context)
        elif chart_type == "enhanced_pie" or chart_type == "pie":
            return generator.create_enhanced_pie_chart(data, title, context)
        elif chart_type == "comparison_combo" or chart_type == "combo":
            return generator.create_comparison_combo_chart(data, title, context)
        elif chart_type == "correlation_scatter" or chart_type == "scatter":
            return generator.create_correlation_scatter(data, title, context)
        elif chart_type == "performance_gauge" or chart_type == "gauge":
            return generator.create_performance_gauge(data, title, context)
        elif chart_type == "kpi_card" or chart_type == "kpi":
            return generator.create_kpi_card(data, title, context)
        elif chart_type == "enhanced_table" or chart_type == "table":
            return generator.create_enhanced_table(data, title)
        else:
            # Default fallback
            return generator.create_professional_bar_chart(data, title, context)
        
    except Exception as e:
        logger.error(f"❌ Chart creation error: {e}")
        return f"""
        <div style='padding:30px;text-align:center;color:#ea4335;font-family:Inter,sans-serif;'>
            <div style='font-size:48px;margin-bottom:16px;'>⚠️</div>
            <div style='font-size:16px;font-weight:500;margin-bottom:8px;'>Chart Generation Error</div>
            <div style='font-size:14px;color:#5f6368;'>{str(e)}</div>
        </div>
        """

# Utility functions for integration
def get_available_chart_types() -> List[str]:
    """Get list of available chart types"""
    return [
        "auto",
        "professional_bar",
        "trend_area", 
        "enhanced_pie",
        "comparison_combo",
        "correlation_scatter",
        "performance_gauge",
        "kpi_card",
        "enhanced_table"
    ]

def analyze_data_for_insights(data: List[Dict], query: str = "") -> Dict:
    """Analyze data and provide insights for chart generation"""
    generator = DashboardChartGenerator()
    return generator.analyze_data_structure(data, query)