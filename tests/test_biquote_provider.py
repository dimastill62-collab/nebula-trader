import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import biquote_provider


class BiquoteProviderTests(unittest.TestCase):
    def test_catalogue_maps_active_metadata_and_live_flag(self):
        rows = [
            {"name": "EURUSD", "description": "Euro / US Dollar", "type": "Forex",
             "exchange": "MT5", "source": "MT5", "hasData": True},
            {"name": "BTCUSD", "description": "Bitcoin / US Dollar", "type": "Crypto",
             "exchange": "MT5", "source": "MT5", "hasData": False},
        ]
        with patch.object(biquote_provider, "_get", return_value=rows) as get:
            items, total = biquote_provider.catalogue(limit=10)
        get.assert_called_once_with("/api/Symbols", {"activeOnly": "true"})
        self.assertEqual(total, 2)
        self.assertEqual(items[0]["symbol"], "EURUSD")
        self.assertTrue(items[0]["open"])
        self.assertFalse(items[1]["open"])

    def test_candles_normalize_iso_times_and_ohlc(self):
        now = datetime.now(timezone.utc).isoformat()
        payload = {"bars": [{
            "openTime": now, "open": 1.1, "high": 1.2, "low": 1.0,
            "close": 1.15, "isOpen": False
        }]}
        with patch.object(biquote_provider, "_get", return_value=payload) as get:
            result = biquote_provider.candles("EURUSD", 60, 120)
        get.assert_called_once()
        self.assertEqual(len(result["candles"]), 1)
        self.assertEqual(result["candles"][0]["close"], 1.15)
        self.assertTrue(result["candles"][0]["closed"])
        self.assertTrue(result["open"])

    def test_only_supported_candle_intervals_are_accepted(self):
        with self.assertRaises(ValueError):
            biquote_provider.candles("EURUSD", 30, 120)

    def test_invalid_symbols_are_rejected_before_request(self):
        with self.assertRaises(ValueError):
            biquote_provider.candles("EUR/USD?bad", 60, 120)


if __name__ == "__main__":
    unittest.main()
