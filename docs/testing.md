# Testing this distribution

The source ZIP and wheel contain the same PyFigEdit package. If you install the source ZIP, run the commands below from its PyFigEdit folder. Only run code you trust.

~~~sh
python install.py
python install.py --check
python launch.py --demo measurements
~~~

The sensor example should contain two lines. Select Sensor A and expand **Line style** to compare stroke patterns. Use **File → Examples → 3D** for the XYZ controls. Open **Wave interference** and press **D**. Set X from −3 to 2 and Y from 2 to 3. Set Z to **Fit visible X / Y** with both margins at 5%. Check that the fitted limits are approximately −0.554 and 0.624. Try **Restore source** and undo.

Choose **Export → Function + DB** and open the saved pair in a new tab. Review the source before choosing **Run**. Check that the new tab retains the drawing and data. Save as a project when you need all the editable tabs and history.

The [validation overview](validation/README.md) describes these checks. Development scripts, research inputs and local test logs are kept in the separate working checkout.
