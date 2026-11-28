# API contract and verification notes

Source: Leopards eCom Merchant API documentation v2.0 and Leopards Push API documentation v1.0, provided by a merchant. Page references below use the printed page numbers for the merchant API and physical page numbers for Push API. The PDFs are not bundled.

## Transport

Both environments use `/api/<operation>/format/json/` (staging `merchantapistaging.leopardscourier.com`, production `merchantapi.leopardscourier.com`). All calls use HTTPS. `api_key` and `api_password` travel as JSON for POST and query parameters for GET-only examples. No arbitrary hosts, endpoints or redirects are accepted. The server uses the POST examples for cities, tracking and bank list (the bank list heading says GET but its sample explicitly sends POST). Status `1` or `"1"` is necessary but not sufficient: validate the error field and documented top-level result shape. Critical mutation identifiers and matching batch order IDs are required. Response fields are preserved except credential values/fields; vendor spelling is not silently normalized.

| Printed page | Endpoint | Request mapping |
| --- | --- | --- |
| 4 | getAllCities | POST, credentials only |
| 8 | trackBookedPacket | POST, comma-separated `track_numbers` |
| 17–20 | bookPacket | POST, documented packet fields, actual weight in grams |
| 21–30 | batch booking | POST, `packets` array; see ambiguity below |
| 31 | cancelBookedPackets | POST, comma-separated `cn_numbers` |
| 34 | generateLoadSheet | POST, `cn_numbers` array, `courier_name`, `courier_code` |
| 37 | downloadLoadSheet | POST, `load_sheet_id`, `response_type=JSON` |
| 41 | getBookedPacketLastStatus | GET, `from_date`, `to_date` |
| 46 | shipperAdviceList | POST, date range and optional city IDs |
| 49 | getShipmentDetailsByOrderID | POST, `shipment_order_id` array |
| 53 | getBankList | POST sample, credentials only |
| 56–57 | createShipper | POST, shipper and bank fields |
| 62 | getPaymentDetails | GET, comma-separated `cn_numbers`, documented max 50 |
| 66 | getTariffDetails | GET, `packet_weight`, shipment type ID, origin/destination IDs, `cod_amount` |
| 69 | getShippingCharges | GET, comma-separated `cn_numbers`, documented max 50 |
| 73 | getInvoices | GET, credentials only (not listed separately in contents) |
| 74 | getShipperDetails | GET, `request_param`, `request_value` |
| 79 | getElectronicProofOfDelivery | GET, singular key `cn_number`, comma-separated values, max 50 |
| 83–84 | shipperAdviceList | POST, `product`, `status`, `origionID`, `destinationID`, `dateFrom`, `toDate`, `Cn_number`, `start`, `length` |
| 87–88 | activityLog | POST, `product`, `status`, `Cn_number`, `start`, `length` |
| 91–92 | updateShipperAdvice | POST, `data` array: `id`, `cn_number`, `shipper_advice_status`, `shipper_remarks` |

## Open questions before production

- Batch booking staging URL says `batchBookPacketsv2`, production says `batchBookPacketv2`, PHP example says `batchBookPacket`. Set the confirmed exact name in `LCS_BATCH_ENDPOINT` only; never probe alternatives with a write.
- `shipperAdviceList` has two request/response schemas. They are exposed separately; verify which one the account accepts. The documented advice codes are RA and RT; their meanings are not defined in the supplied section. Ask the carrier before submitting.
- Tariff sample contains a misplaced query-string delimiter for `cod_amount`; the implementation sends it as a normal query parameter. Tariff weight unit and type ID mapping need confirmation (booking weight is explicitly grams).
- Some tracking response fields are inconsistent (`status_reamrks`, `status_remarks`, `Staus`, etc.). Return raw keys, do not assume a stable normalized schema.
- Shipper lookup parameter names and ID constraints are not enumerated. Creation may return username/password; these fields are stripped. Confirm account onboarding workflow with carrier.
- `downloadLoadSheet` also documents a binary PDF mode at a different path; not implemented in v0.2.0. Some carrier examples contain malformed illustrative JSON; actual response compatibility must be tested. Native invoice list pagination is not documented.
- No documented mutation idempotency token, rate limit, event signature, webhook timezone, retry schedule, or end-to-end payout reconciliation contract. No automatic retry or Shopify integration is claimed. Local reservation hashes are a fail-closed guard, not carrier-side idempotency.

## Push API v1.0

Physical pages 2–4 describe an HTTP POST callback, optional agreed authentication/custom headers, JSON batch events, HTTP 202 on success, 401 on unauthorized requests and 400 on invalid input. The example error body is malformed in the PDF; the implementation uses a valid array of string errors. Storage errors return 503 as a local design decision. Unknown status values are retained. The 1 MiB and 500-event caps are local, not carrier requirements. SQLite inserts are transactional and duplicates are suppressed by CN/status/activity timestamp; if the carrier sends distinct events at the same second with identical status, they are intentionally collapsed.

Physical page 5 documents the following codes:

| Code | Meaning | Terminal per source |
| --- | --- | --- |
| RC | Consignment booked (scanned at facility) | No |
| AC | Assigned to courier (out for delivery) | No |
| DV | Delivered | Yes |
| PN1 | First forward attempt | No |
| PN2 | Second forward attempt | No |
| RO | Being returned | No |
| RN1 | First reverse attempt | No |
| RN2 | Second reverse attempt | No |
| RW | Returned to warehouse | Yes |
| DW | Delivered to warehouse | Yes |
| RS | Returned to shipper | Yes |
| DR | Delivered to vendor | Yes |
| AR | Arrived at station | No |
| DP | Dispatched | No |
| NR | Ready for return | No |
| SP | Shipment picked | No |

The receiver does not infer event ordering or automatically change order/payment status. Query the authoritative carrier API when resolving conflicts.

## Additional ambiguity

The JSON load-sheet URL is printed with no trailing slash, while many other examples use one; the client currently uses `/format/json/` consistently. The PDF example uses `/downloadLoadSheet/` with `response_type`. Confirm the JSON path in staging rather than adding redirects or silent fallbacks. For VPC only, the local model accepts two letters followed by eight or nine digits (the document describes ten-character CNs but also shows eleven-character reverse CN examples); verify additional formats with the carrier.
