"""
PDR Analyzer - GitHub Version
Uses Twelve Data Python Client
https://github.com/twelvedata/twelvedata-python
"""

import time
import pandas as pd
from datetime import datetime
from twelvedata import TDClient

# =============================================================================
# CONFIGURATION - ENTER YOUR API KEY HERE
# =============================================================================

API_KEY = "YOUR_TWELVE_DATA_API_KEY_HERE"  # ← Replace this!

# =============================================================================
# Select pairs to analyze
# =============================================================================

FOREX_PAIRS = [
    'EUR/USD', 'GBP/USD', 'USD/JPY', 'AUD/USD', 'USD/CAD',
    'NZD/USD', 'EUR/GBP', 'EUR/JPY', 'GBP/JPY', 'AUD/JPY'
]

GOLD_INDICES = ['XAU/USD']

PAIRS = FOREX_PAIRS + GOLD_INDICES

# =============================================================================
# Helper Functions
# =============================================================================

def calculate_spread_pips(spread, pair):
    """Convert spread to pips"""
    if 'JPY' in pair:
        return spread * 100
    elif pair in ['XAU/USD', 'NAS100', 'US30']:
        return spread
    else:
        return spread * 10000

def calculate_pdr_direction(high, low, open_price, close):
    """Calculate PDR direction"""
    body_size = abs(close - open_price)
    range_val = high - low
    
    if range_val == 0:
        return 'Sideways', 0, 0
    
    body_percent = (body_size / range_val) * 100
    close_position = ((close - low) / range_val) * 100
    
    if body_percent >= 60:
        direction = 'Up' if close > open_price else 'Down'
    elif close_position >= 70:
        direction = 'Up'
    elif close_position <= 30:
        direction = 'Down'
    else:
        direction = 'Sideways'
    
    return direction, body_percent, close_position

def get_currency_strength(td_client, currency):
    """Calculate currency strength across timeframes"""
    major_pairs = {
        'USD': 'EUR/USD', 'EUR': 'EUR/USD', 'GBP': 'GBP/USD',
        'JPY': 'USD/JPY', 'AUD': 'AUD/USD', 'NZD': 'NZD/USD',
        'CAD': 'USD/CAD', 'CHF': 'USD/CHF', 'XAU': 'XAU/USD'
    }
    
    proxy_pair = major_pairs.get(currency, 'EUR/USD')
    strength = {}
    
    timeframes = [
        {'key': 'D1', 'interval': '1day', 'periods': 5},
        {'key': 'H4', 'interval': '4h', 'periods': 6},
        {'key': 'H1', 'interval': '1h', 'periods': 8}
    ]
    
    for tf in timeframes:
        try:
            time.sleep(1)
            ts = td_client.time_series(
                symbol=proxy_pair.replace('/', ''),
                interval=tf['interval'],
                outputsize=tf['periods']
            )
            data = ts.as_pandas()
            
            if data is not None and len(data) >= tf['periods']:
                prices = data['close'].tolist()
                advances = sum(1 if prices[i] > prices[i-1] else -1 if prices[i] < prices[i-1] else 0 
                             for i in range(1, len(prices)))
                
                is_base = proxy_pair.split('/')[0] == currency
                multiplier = 1 if is_base else -1
                normalized_adv = round((advances / (len(prices) - 1)) * 3) * multiplier
                strength[tf['key']] = normalized_adv
            else:
                strength[tf['key']] = 0
        except Exception as e:
            print(f"⚠️  {tf['key']} strength error for {currency}: {e}")
            strength[tf['key']] = 0
    
    return strength

def get_adv_confluence(base_d1, base_h4, base_h1, quote_d1, quote_h4, quote_h1):
    """Determine trading signal"""
    base_bullish = base_d1 > 0 and base_h4 > 0 and base_h1 > 0
    base_bearish = base_d1 < 0 and base_h4 < 0 and base_h1 < 0
    quote_bullish = quote_d1 > 0 and quote_h4 > 0 and quote_h1 > 0
    quote_bearish = quote_d1 < 0 and quote_h4 < 0 and quote_h1 < 0
    
    if base_bullish and quote_bearish:
        return "STRONG BUY", "🚀"
    elif base_bearish and quote_bullish:
        return "STRONG SELL", "📉"
    elif base_bullish or quote_bearish:
        return "MODERATE BUY", "↗️"
    elif base_bearish or quote_bullish:
        return "MODERATE SELL", "↘️"
    else:
        return "NO TRADE", "⚠️"

# =============================================================================
# Main Analysis
# =============================================================================

def analyze_pdr(td_client, pair):
    """Analyze PDR for a currency pair"""
    print(f"\n{'='*70}")
    print(f"Analyzing: {pair}")
    print(f"{'='*70}")
    
    try:
        symbol = pair.replace('/', '')
        
        # Fetch data
        print("📊 Fetching time series...")
        ts = td_client.time_series(symbol=symbol, interval='1day', outputsize=3)
        ts_data = ts.as_pandas()
        
        if ts_data is None or len(ts_data) < 2:
            print(f"❌ Insufficient data for {pair}")
            return None
        
        time.sleep(1)
        
        print("💱 Fetching quote...")
        quote = td_client.quote(symbol=symbol)
        quote_data = quote.as_json()
        time.sleep(1)
        
        print("📈 Fetching ATR...")
        atr = td_client.time_series(symbol=symbol, interval='1day', outputsize=14).with_atr(time_period=14)
        atr_data = atr.as_pandas()
        time.sleep(1)
        
        # Extract values
        prev_day = ts_data.iloc[1]
        curr_day = ts_data.iloc[0]
        
        high = float(prev_day['high'])
        low = float(prev_day['low'])
        open_price = float(prev_day['open'])
        close = float(prev_day['close'])
        current_price = float(curr_day['close'])
        
        direction, body_percent, close_position = calculate_pdr_direction(high, low, open_price, close)
        
        # Spread
        spread_pips = 0
        if 'bid' in quote_data and 'ask' in quote_data:
            spread = float(quote_data['ask']) - float(quote_data['bid'])
            spread_pips = calculate_spread_pips(spread, pair)
        
        # ATR
        atr_pips = 'N/A'
        if atr_data is not None and 'atr' in atr_data.columns and len(atr_data) > 0:
            atr_val = float(atr_data['atr'].iloc[0])
            atr_pips = f"{calculate_spread_pips(atr_val, pair):.2f}"
        
        # Currency strengths
        base_currency, quote_currency = pair.split('/')
        
        print(f"💪 Calculating {base_currency} strength...")
        base_strength = get_currency_strength(td_client, base_currency)
        
        print(f"💪 Calculating {quote_currency} strength...")
        quote_strength = get_currency_strength(td_client, quote_currency)
        
        confluence_signal, confluence_icon = get_adv_confluence(
            base_strength['D1'], base_strength['H4'], base_strength['H1'],
            quote_strength['D1'], quote_strength['H4'], quote_strength['H1']
        )
        
        # Print results
        print(f"\n{'─'*70}")
        print(f"PDR DIRECTION: {direction}")
        print(f"SIGNAL: {confluence_icon} {confluence_signal}")
        print(f"SPREAD: {spread_pips:.2f} pips | ATR: {atr_pips} pips")
        print(f"{base_currency}: D1:{base_strength['D1']:+d} H4:{base_strength['H4']:+d} H1:{base_strength['H1']:+d}")
        print(f"{quote_currency}: D1:{quote_strength['D1']:+d} H4:{quote_strength['H4']:+d} H1:{quote_strength['H1']:+d}")
        print(f"{'─'*70}")
        
        return {
            'pair': pair,
            'direction': direction,
            'high': high,
            'low': low,
            'open': open_price,
            'close': close,
            'current_price': current_price,
            'spread_pips': f"{spread_pips:.2f}",
            'atr_pips': atr_pips,
            'base_adv_d1': base_strength['D1'],
            'base_adv_h4': base_strength['H4'],
            'base_adv_h1': base_strength['H1'],
            'quote_adv_d1': quote_strength['D1'],
            'quote_adv_h4': quote_strength['H4'],
            'quote_adv_h1': quote_strength['H1'],
            'confluence_signal': confluence_signal
        }
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return None

# =============================================================================
# Main Execution
# =============================================================================

def main():
    print("\n" + "="*70)
    print(" PDR ANALYZER - TWELVE DATA INTEGRATION")
    print("="*70)
    
    td_client = TDClient(apikey=API_KEY)
    results = []
    
    for i, pair in enumerate(PAIRS, 1):
        print(f"\n[{i}/{len(PAIRS)}] Processing {pair}...")
        result = analyze_pdr(td_client, pair)
        if result:
            results.append(result)
        if i < len(PAIRS):
            time.sleep(2)
    
    if results:
        df = pd.DataFrame(results)
        filename = f"pdr_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        df.to_csv(filename, index=False)
        print(f"\n✅ Results exported to: {filename}")
        print(f"\nTotal analyzed: {len(results)}")
        print(f"Up: {len([r for r in results if r['direction'] == 'Up'])}")
        print(f"Down: {len([r for r in results if r['direction'] == 'Down'])}")
        print(f"Strong Buy: {len([r for r in results if r['confluence_signal'] == 'STRONG BUY'])}")
    else:
        print("\n❌ No results")
    
    print("\n✅ Done!\n")

if __name__ == "__main__":
    main()
```

4. Click **"Commit changes"** (green button)

---

## ✅ **STEP 3: Create requirements.txt**

1. Click **"Add file"** → **"Create new file"**
2. Name it: **`requirements.txt`**
3. Paste:
```
twelvedata
pandas
