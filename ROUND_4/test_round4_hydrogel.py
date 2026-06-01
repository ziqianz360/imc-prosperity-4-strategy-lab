import importlib
import sys
import types
import unittest


class FakeOrder:
    def __init__(self, symbol: str, price: int, quantity: int) -> None:
        self.symbol = symbol
        self.price = price
        self.quantity = quantity

    def __repr__(self) -> str:
        return f"FakeOrder({self.symbol!r}, {self.price!r}, {self.quantity!r})"

    def __eq__(self, other) -> bool:
        return (
            isinstance(other, FakeOrder)
            and self.symbol == other.symbol
            and self.price == other.price
            and self.quantity == other.quantity
        )


class FakeOrderDepth:
    def __init__(self, buy_orders=None, sell_orders=None) -> None:
        self.buy_orders = buy_orders or {}
        self.sell_orders = sell_orders or {}


class FakeTrade:
    def __init__(self, buyer: str, seller: str, quantity: int) -> None:
        self.buyer = buyer
        self.seller = seller
        self.quantity = quantity


class FakeState:
    def __init__(self, traderData="", timestamp=300000, order_depths=None, market_trades=None, position=None) -> None:
        self.traderData = traderData
        self.timestamp = timestamp
        self.order_depths = order_depths or {}
        self.market_trades = market_trades or {}
        self.position = position or {}


fake_datamodel = types.SimpleNamespace(
    Order=FakeOrder,
    OrderDepth=FakeOrderDepth,
    TradingState=FakeState,
)
sys.modules["datamodel"] = fake_datamodel
round4_hydrogel = importlib.import_module("round4_hydrogel")


class HydrogelTraderTests(unittest.TestCase):
    def test_buy_orders_respect_capacity_and_iteration_cap(self):
        state = FakeState(
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    sell_orders={9978: -30, 9979: -30},
                )
            },
            position={"HYDROGEL_PACK": 170},
        )

        orders = round4_hydrogel.HydrogelTrader().get_orders(state, mark_shift=0.0)

        self.assertEqual(sum(order.quantity for order in orders), 30)
        self.assertEqual(orders, [FakeOrder("HYDROGEL_PACK", 9978, 30)])

    def test_sell_orders_respect_capacity_and_iteration_cap(self):
        state = FakeState(
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    buy_orders={10028: 30, 10029: 30},
                )
            },
            position={"HYDROGEL_PACK": -170},
        )

        orders = round4_hydrogel.HydrogelTrader().get_orders(state, mark_shift=0.0)

        self.assertEqual(sum(-order.quantity for order in orders), 30)
        self.assertEqual(orders, [FakeOrder("HYDROGEL_PACK", 10029, -30)])

    def test_total_take_is_capped_per_iteration(self):
        state = FakeState(
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    sell_orders={9970: -40, 9971: -40, 9972: -40},
                )
            },
        )

        orders = round4_hydrogel.HydrogelTrader().get_orders(state, mark_shift=0.0)

        self.assertEqual(
            sum(order.quantity for order in orders),
            round4_hydrogel.MAX_TAKE_PER_ITER,
        )

    def test_early_timestamp_uses_smaller_position_limit(self):
        state = FakeState(
            timestamp=0,
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    sell_orders={9970: -200},
                )
            },
            position={"HYDROGEL_PACK": 70},
        )

        orders = round4_hydrogel.HydrogelTrader().get_orders(state, mark_shift=0.0)

        self.assertEqual(sum(order.quantity for order in orders), round4_hydrogel.EARLY_MAX_TAKE_PER_ITER)

    def test_early_local_filter_blocks_regime_shift_sell(self):
        state = FakeState(
            timestamp=0,
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    buy_orders={10022: 30},
                )
            },
        )

        orders = round4_hydrogel.HydrogelTrader().get_orders(
            state,
            mark_shift=0.0,
            local_mid=10021.5,
        )

        self.assertEqual(orders, [])

    def test_early_local_filter_allows_small_true_extreme(self):
        state = FakeState(
            timestamp=0,
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    buy_orders={10026: 30},
                )
            },
        )

        orders = round4_hydrogel.HydrogelTrader().get_orders(
            state,
            mark_shift=0.0,
            local_mid=10020.0,
        )

        self.assertEqual(orders, [FakeOrder("HYDROGEL_PACK", 10026, -round4_hydrogel.EARLY_MAX_TAKE_PER_ITER)])

    def test_early_ema_fair_reduces_regime_shift_trade(self):
        state = FakeState(
            timestamp=0,
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    buy_orders={10020: 30},
                )
            },
        )

        orders = round4_hydrogel.HydrogelTrader().get_orders(
            state,
            mark_shift=0.0,
            local_mid=10018.0,
        )

        self.assertEqual(orders, [])

    def test_late_timestamp_does_not_use_local_entry_filter(self):
        state = FakeState(
            timestamp=300000,
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    buy_orders={10022: 30},
                )
            },
        )

        orders = round4_hydrogel.HydrogelTrader().get_orders(
            state,
            mark_shift=0.0,
            local_mid=10020.0,
        )

        self.assertEqual(orders, [FakeOrder("HYDROGEL_PACK", 10022, -30)])

    def test_trader_data_survives_empty_and_malformed_json(self):
        trader = round4_hydrogel.HydrogelTrader()

        self.assertEqual(trader.load_state(""), {"hydrogel_signal": 0.0})
        self.assertEqual(trader.load_state("not json"), {"hydrogel_signal": 0.0})

    def test_mark_signal_updates_and_is_persisted(self):
        trader = round4_hydrogel.Trader()
        state = FakeState(
            traderData="",
            order_depths={"HYDROGEL_PACK": FakeOrderDepth()},
            market_trades={
                "HYDROGEL_PACK": [
                    FakeTrade("Mark 14", "Mark 38", 4),
                    FakeTrade("Mark 22", "Mark 38", 3),
                ]
            },
        )

        _, _, trader_data = trader.run(state)

        loaded = round4_hydrogel.HydrogelTrader().load_state(trader_data)
        self.assertEqual(loaded["hydrogel_signal"], -1.0)

    def test_mid_ema_is_persisted(self):
        trader = round4_hydrogel.Trader()
        state = FakeState(
            traderData="",
            order_depths={
                "HYDROGEL_PACK": FakeOrderDepth(
                    buy_orders={10000: 10},
                    sell_orders={10016: -10},
                )
            },
        )

        _, _, trader_data = trader.run(state)

        loaded = round4_hydrogel.HydrogelTrader().load_state(trader_data)
        self.assertEqual(loaded["hydrogel_mid_ema"], 10008.0)


if __name__ == "__main__":
    unittest.main()
