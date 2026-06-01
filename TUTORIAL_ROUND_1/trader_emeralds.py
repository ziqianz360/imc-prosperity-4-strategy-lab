"""
EMERALDS Trading Strategy for IMC Prosperity 4 Tutorial Round

Product Characteristics:
- Price is EXTREMELY stable around 10000 (only 3 unique values: 9996, 10000, 10004)
- Mean: 9999.9976, Std: 0.72
- Spread is consistently 16 (bid=9992, ask=10008) or sometimes 8
- Strong negative autocorrelation (-0.49) - price tends to revert quickly
- Position limit: 20

Strategy: Market making around fair value = 10000
- Buy when ask < 10000 (aggressive) or place bid at 9993-9995 (passive)
- Sell when bid > 10000 (aggressive) or place ask at 10005-10007 (passive)
"""

from datamodel import Order


class Trader:
    def run(self, state: TradingState):
        """Main entry point called by the exchange."""
        result = {}
        
        for product in state.order_depths:
            order_depth = state.order_depths[product]
            current_position = state.position.get(product, 0)
            
            if product == "EMERALDS":
                orders = self.run_emeralds(state, product, order_depth, current_position)
                result[product] = orders
            # Add other product handlers here
            
        return result, 0, ""
    
    def run_emeralds(self, state, product, order_depth, current_position):
        """
        Market making strategy for EMERALDS.
        
        Args:
            state: TradingState object
            product: Product name ("EMERALDS")
            order_depth: OrderDepth object with bid/ask data
            current_position: Current position for this product
            
        Returns:
            List of Order objects for this product
        """
        orders = []
        fair_value = 10000
        position_limit = 20
        
        # Get best bid and ask
        best_bid = max(order_depth.buy_orders.keys()) if order_depth.buy_orders else None
        best_ask = min(order_depth.sell_orders.keys()) if order_depth.sell_orders else None
        
        # Calculate available capacity for buying and selling
        buy_capacity = position_limit - current_position
        sell_capacity = current_position + position_limit  # Can sell to -20
        
        # ==================== AGGRESSIVE ORDERS (Take Liquidity) ====================
        
        # Buy aggressively if best ask is below fair value
        if best_ask is not None and best_ask < fair_value and buy_capacity > 0:
            # Take all available volume at prices below fair value
            for ask_price in sorted(order_depth.sell_orders.keys()):
                if ask_price < fair_value:
                    volume_available = abs(order_depth.sell_orders[ask_price])
                    volume_to_buy = min(volume_available, buy_capacity)
                    if volume_to_buy > 0:
                        orders.append(Order(product, ask_price, volume_to_buy))
                        buy_capacity -= volume_to_buy
                else:
                    break
        
        # Sell aggressively if best bid is above fair value
        if best_bid is not None and best_bid > fair_value and sell_capacity > 0:
            # Take all available volume at prices above fair value
            for bid_price in sorted(order_depth.buy_orders.keys(), reverse=True):
                if bid_price > fair_value:
                    volume_available = order_depth.buy_orders[bid_price]
                    volume_to_sell = min(volume_available, sell_capacity)
                    if volume_to_sell > 0:
                        orders.append(Order(product, bid_price, -volume_to_sell))
                        sell_capacity -= volume_to_sell
                else:
                    break
        
        # ==================== PASSIVE ORDERS (Provide Liquidity) ====================
        
        # Place passive buy orders at 9995 (above best bid 9992, below fair 10000)
        # This gives us a chance to buy slightly cheaper than fair value
        passive_bid_price = 9995
        if passive_bid_price < fair_value and buy_capacity > 0:
            passive_buy_volume = min(5, buy_capacity)
            if passive_buy_volume > 0:
                orders.append(Order(product, passive_bid_price, passive_buy_volume))
        
        # Place passive sell orders at 10005 (below best ask 10008, above fair 10000)
        # This gives us a chance to sell slightly higher than fair value
        passive_ask_price = 10005
        if passive_ask_price > fair_value and sell_capacity > 0:
            passive_sell_volume = min(5, sell_capacity)
            if passive_sell_volume > 0:
                orders.append(Order(product, passive_ask_price, -passive_sell_volume))
        
        # ==================== POSITION UNWINDING (Risk Management) ====================
        
        # If we have a large long position, unwind more aggressively
        if current_position >= 15 and sell_capacity > 0:
            if best_bid is not None and best_bid >= fair_value - 5:  # Accept slightly lower price
                volume_to_sell = min(5, sell_capacity)
                if volume_to_sell > 0:
                    orders.append(Order(product, best_bid, -volume_to_sell))
        
        # If we have a large short position, unwind more aggressively
        if current_position <= -15 and buy_capacity > 0:
            if best_ask is not None and best_ask <= fair_value + 5:  # Accept slightly higher price
                volume_to_buy = min(5, buy_capacity)
                if volume_to_buy > 0:
                    orders.append(Order(product, best_ask, volume_to_buy))
        
        return orders
