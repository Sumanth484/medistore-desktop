# Thermal Receipt Printer Setup (HPRT 80 mm USB)

This document explains how MediStore Desktop prints customer bills on an
HPRT 80 mm USB thermal printer without a browser or Windows print dialog.

## How printing works

1. The cashier completes a sale in Billing. The backend saves the invoice to
   SQLite and returns the saved invoice ID.
2. If `printers.auto_print` is true, the Billing screen calls
   `POST /sales/invoices/{invoice_id}/print`.
3. The backend reads the saved invoice, lines, payments and shop settings from
   SQLite. It never trusts totals from the browser and never recalculates tax
   or totals.
4. `backend/app/printing/receipt.py` builds an ASCII-safe 80 mm receipt.
   `backend/app/printing/escpos.py` encodes it as ESC/POS bytes.
5. `backend/app/printing/spooler.py` sends the bytes as a RAW job to the
   selected Windows printer queue with `win32print` (pywin32).
6. The attempt is saved in the `print_job` table. Status `submitted` means
   Windows spooler accepted the job. It does not prove that paper physically
   printed.

A print failure never cancels or repeats the sale. The invoice stays saved.
The cashier sees "Bill ... saved. Printing failed: ..." with a
**Retry printing** button. Each retry is a new attempt with a new attempt
number.

## Supported setup

- Windows 10 22H2 or Windows 11 (64-bit).
- An HPRT 80 mm USB thermal receipt printer installed as a Windows printer
  queue.
- The printer's Windows driver for the exact model (for example HPRT TP80,
  TP805, TP808 or another model).
- MediStore Desktop with the backend package that includes pywin32.
- The default receipt width is 80 mm and 48 characters per line. Both are
  settings. Calibrate `chars_per_line` to your printer if text wraps wrongly.

## Install the HPRT Windows driver

1. Download the Windows driver for your exact HPRT model from the HPRT
   website or the CD/USB supplied with the printer.
2. Connect the printer to power and to the PC with the USB cable.
3. Turn the printer on. Windows should detect the USB device.
4. Install the driver and create the printer queue. Use the USB port that
   Windows assigns (often `USB001`).
5. Print a Windows test page from **Settings > Bluetooth & devices >
   Printers & scanners > your HPRT printer > Print test page**.
6. Note the exact queue name. You will select this name in MediStore.

MediStore does not bundle or install printer drivers. Driver install and
driver redistribution terms belong to the printer maker.

## Select the printer in MediStore

1. Sign in as Owner.
2. Open **Settings > Printers**.
3. In **Installed printer**, select the HPRT queue name.
4. Check the other fields:
   - **Paper width (mm)**: 80 for standard HPRT 80 mm paper.
   - **Characters per line**: 48 by default. Use 42 or 40 if lines wrap badly,
     or a higher value if there is unused space on the right.
   - **Auto printing**: keep checked to print after each saved bill.
   - **Copies**: 1 to 5. Copies are printed in one spooler job.
   - **Feed lines after bill**: paper feed after the footer (0 to 10).
   - **Printer code page**: CP437 by default. Other options are CP850, CP858
     and Windows-1252.
   - **Cutter**: off by default. Enable it only after you verify that your
     model accepts the cut command.
   - **Cutter mode**: partial or full cut. The commands are
     `GS V 66 0` (partial) and `GS V 0` (full).
5. Click **Save printer settings**.
6. Click **Test print**.
7. Check the printed test slip. If it is blank, garbled or cut in the wrong
   place, see Troubleshooting.

## Automatic printing

- When `Auto printing` is on, the Billing screen prints after every saved bill
  and after finalising a held bill.
- The button reads **Save & print**. When auto printing is off, the button
  reads **Save bill** and no automatic print is sent.
- The backend fetches the invoice from SQLite by ID. The browser sends only
  the invoice ID, an optional copy count and an optional request key.
- Repeated clicks are blocked in the UI while a print is in progress. When
  your client sends the same `request_key` twice, the backend returns the
  existing print-job record instead of submitting a second Windows job.

## Print-job history and status

- **Settings > Printers** shows the current Windows status of the selected
  printer, jobs waiting in the queue, a **Test print** button and the recent
  print-job table.
- Each row shows time, invoice number or "Test receipt", status
  (`Submitted to Windows` or `Failed`), attempt number, copies, Windows job ID
  and error text.
- `GET /sales/invoices/{invoice_id}/print-jobs` returns the attempts for one
  invoice.
- `GET /printer/jobs` returns the latest attempts for all invoices and test
  receipts.
- Each row in **Billing > Invoices** has a **Reprint** button. It creates a new
  print attempt for the saved invoice. If the previous attempt failed, the new
  row shows the next attempt number.
- If the printer status shows **Not configured**, select a printer in
  Settings > Printers.

## Troubleshooting

| Symptom | What to check |
|---|---|
| "No invoice printer is configured" | Select the HPRT queue in Settings > Printers and save. |
| "Printer '...' is not available" | The queue name does not match Windows. Reinstall the driver or pick the current queue name. Check the USB cable and power. |
| "is not ready (Offline)" or "Not available" | Turn the printer on. Reconnect the USB cable. Check that the correct USB port is selected in the driver. |
| "Paper out" | Put a new 80 mm roll in and close the cover. Make sure the paper feeds with the thermal side facing the print head. |
| "Cover open" | Close the printer cover fully. |
| "Paused" | Open Windows **Printers & scanners > your printer > Open print queue** and click **Resume**. Or restart the Windows Print Spooler service. |
| Printer prints nothing but job shows Submitted | Windows accepted the job. Check the Windows queue for a paused or errored document. Check the USB cable, power and paper. Some USB drivers report status poorly. |
| Garbled characters | Try code page CP850, CP858 or Windows-1252. Check that the driver uses RAW/ESC-POS pass-through and not a text-only mode. |
| Text wraps badly | Lower `chars_per_line` (for example 42 or 40). |
| Rupee symbol issue | The receipt uses `INR` instead of `₹` on purpose. The printer code page may not contain the rupee glyph. Verify before adding a raster font. |
| Cutter does not cut | Leave cutter off unless your exact HPRT model supports the selected cut command. Some models have no cutter or need a different command. |
| App does not start with printer disconnected | Expected: the app starts normally. Set up or turn on the printer, then use Retry or Reprint. |

After fixing the problem, click **Refresh status**, print a **Test print**, then
use **Retry printing** on the sale or **Reprint** in Billing > Invoices.

## How to verify ESC/POS compatibility

1. Select the printer and leave the cutter off.
2. Click **Test print**.
3. Confirm the test receipt is readable and the bold/double-height heading
   prints correctly.
4. Print one real bill and check the medicine lines, tax rows, total and
   footer.
5. Try each code page only if text is wrong.
6. Enable cutting only after confirming the model has a cutter and its manual
   lists the supported `GS V` command. Then print one bill and check the cut.

## Limitations of Windows spooler status

- `StartDocPrinter`, `WritePrinter` and the returned Windows job ID only show
  that the Windows spooler accepted the RAW data into the queue.
- Windows does not give MediStore a reliable "paper came out" signal for most
  USB thermal printers. The app reports `submitted`, not "printed".
- Status bits from `GetPrinter` are driver dependent. Some drivers always
  report Ready or report Offline when the cover is open or paper is empty.
- Use the physical printer, the Windows print queue and the print-job history
  together when diagnosing a problem.

## Manual Windows hardware test checklist

- [ ] HPRT printer is connected by USB and powered on.
- [ ] Windows test page prints from the HPRT queue.
- [ ] MediStore Settings > Printers lists the HPRT queue.
- [ ] Printer status shows Online.
- [ ] Test print from MediStore prints clearly.
- [ ] Sale with Save & print prints automatically with no print dialog.
- [ ] Receipt shows shop header, GSTIN (if set), bill number, date/time,
      customer, medicine lines, totals, payment and footer.
- [ ] Printer switched off: sale succeeds, error message shows, retry works
      after power on.
- [ ] USB cable disconnected: sale succeeds, error message shows, retry works
      after reconnect.
- [ ] Paper empty (if the driver reports it): clear error, retry after new roll.
- [ ] Cover open (if the driver reports it): clear error, retry after closing.
- [ ] Queue paused in Windows: clear error, resume queue, retry works.
- [ ] Reprint from Billing > Invoices prints a new attempt.
- [ ] Restart the application: printer selection and settings remain.
- [ ] Install from the packaged EXE and repeat Test print and Save & print.

## Packaging notes

- `pywin32` is a backend dependency for Windows only:
  `pywin32==312; sys_platform == 'win32'`.
- `packaging/build.ps1` passes `--hidden-import win32print`,
  `--hidden-import win32api`, `--hidden-import win32con` and
  `--collect-all pywin32_system32` to PyInstaller for the backend EXE.
- No printer driver is copied into the installer.
- The application must reach the backend print endpoint on the same
  `127.0.0.1` origin with the signed-in bearer token. There is no endpoint
  for arbitrary files or arbitrary raw bytes.
