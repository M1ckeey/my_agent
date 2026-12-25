import json
import unittest
from unittest.mock import patch

from tools.mcp_local import zotero_mcp as z


class LocalTests(unittest.TestCase):
    @patch("tools.mcp_local.zotero_mcp.get")
    def test_search(self,get):
        row = {"key":"ABCD1234","data":{"title":"论文","abstractNote":"摘要"}}
        get.return_value = [row]
        result = json.loads(z.search_papers("论文", 100))
        self.assertNotIn("abstract", result[0])
        self.assertEqual(get.call_args.kwargs["limit"],10)
        get.return_value=row
        self.assertEqual(json.loads(z.get_paper("ABCD1234"))["abstract"],"摘要")
        with self.assertRaises(ValueError):
            z.get_paper("../items")
