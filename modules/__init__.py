"""Country-specific modules.

Visa/work-authorization logic is deliberately NOT hard-coded to the US
throughout the app - it's organized so a country can be added as a sibling
package here (``modules/uk/``, ``modules/eu/``, ``modules/canada/``, ...)
without touching the generic engine. Only ``modules/us`` is implemented in
this release; the others are left unimplemented rather than shipped as fake
support (see README's Known Limitations).
"""
