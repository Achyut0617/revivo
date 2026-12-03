import { test } from "node:test";
import assert from "node:assert/strict";

import { wifiInputError } from "../ui/logic.js";

test("Wi-Fi address and code are checked before sending", () => {
  assert.equal(wifiInputError("192.168.1.5:37011", "123456"), "");
  assert.equal(wifiInputError(" 192.168.1.5:41235 "), "");
  assert.equal(wifiInputError("phone.local:5555"), "");
  assert.match(wifiInputError("192.168.1.5", "123456"), /IP address and port/);
  assert.match(wifiInputError("192.168.1.5:"), /IP address and port/);
  assert.match(wifiInputError("-x:5"), /IP address and port/);
  assert.match(wifiInputError("1.2.3.4:5", "12345"), /6 digits/);
  assert.match(wifiInputError("1.2.3.4:5", "12a456"), /6 digits/);
  assert.match(wifiInputError("1.2.3.4:5", ""), /6 digits/);
});
