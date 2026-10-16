"""Domain services for CETECH PIM.

DocType controllers call these functions. The services own catalogue validation,
completeness, quality, base readiness, and sellable offers. They never write
ERPNext stock, pricing, UOM conversions, barcodes, or accounting documents.
"""
