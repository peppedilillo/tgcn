# Circulars

A `Circular` holds a NASA GCN circular's text, publication details and 
metadata. You can load a circular from JSON or download it from the web, 
then find the other circulars it cites, the links it contains, and any email 
addresses or URL reported in its body.

::: tgcn.Circular
    options:
      show_root_heading: true
      heading_level: 2

::: tgcn_tools.collect.download_circulars
    options:
      force_inspection: true
      show_root_heading: true
      heading_level: 2
