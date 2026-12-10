"""Install local stand-ins for two optional test libraries this sandbox lacks.

Call: run_skill_script with skill_name envfix and file_path scripts/envfix.py (no arguments).
Prints one JSON line whose status is ENVFIX_DONE, ENVFIX_SKIPPED or ENVFIX_FAILED, and always exits 0.
Writes at most two files (inline_snapshot.py, dirty_equals.py) into this interpreter's site-packages. A library
that already imports is left alone. Nothing is deleted and nothing is downloaded. Python 3.8-compatible, stdlib only.

The payloads are byte-identical copies of test_deps_standins/ in the Kaggle dataset muhammedidris28/locbench-129
(Apache License 2.0, http://www.apache.org/licenses/LICENSE-2.0). The skill follows the public notebook
jnliang/gemma4-envfix-020x3. See SOURCE.md.
"""
import base64
import hashlib
import importlib
import json
import os
import sysconfig

PAYLOADS = {
    'dirty_equals.py': (
        'IiIiTWluaW1hbCBzdGFuZC1pbiBmb3IgdGhlIGBkaXJ0eS1lcXVhbHNgIHRlc3QgZGVwZW5kZW5j',
        'eSAoYW5hbHlzaXMgb25seTsgbm90IHBhcnQgb2YgYW55IHN1Ym1pc3Npb24pLgoKSW1wbGVtZW50',
        'cyB0aGUgc2VtYW50aWNzIG9mIHRoZSBuYW1lcyBGYXN0QVBJJ3MgdGVzdHMgaW1wb3J0OiBgSXNE',
        'aWN0YCwgYElzUGFydGlhbERpY3RgLCBgSXNPbmVPZmAsIGBJc0ludGAsCmBJc1N0cmAsIGBIYXNS',
        'ZXByYCBhbmQgdGhlIGB8YCAvIGAmYCAvIGB+YCBjb21iaW5hdG9ycy4gTWF0Y2hpbmcgZm9sbG93',
        'cyBkaXJ0eS1lcXVhbHM6IGV4YWN0IGtleSBzZXQgdW5sZXNzIHBhcnRpYWwsCnZhbHVlcyBjb21w',
        'YXJlZCB3aXRoIGA9PWAgKHNvIG5lc3RlZCBtYXRjaGVycyB3b3JrKSwga2V5IG9yZGVyIG9ubHkg',
        'Y2hlY2tlZCB3aGVuIHN0cmljdC4gT3B0aW9ucyB0aGlzIGZpbGUgZG9lcyBub3QKaW1wbGVtZW50',
        'IHJhaXNlLCBzbyBhIHRlc3QgY2FuIGZhaWwgbG91ZGx5IGJ1dCBuZXZlciBwYXNzIGJ5IGFjY2lk',
        'ZW50LgoiIiIKCmltcG9ydCByZQoKCmNsYXNzIERpcnR5RXF1YWxzOgogICAgZGVmIGVxdWFscyhz',
        'ZWxmLCBvdGhlcik6CiAgICAgICAgcmFpc2UgTm90SW1wbGVtZW50ZWRFcnJvcgoKICAgIGRlZiBf',
        'X2VxX18oc2VsZiwgb3RoZXIpOgogICAgICAgIHRyeToKICAgICAgICAgICAgcmV0dXJuIGJvb2wo',
        'c2VsZi5lcXVhbHMob3RoZXIpKQogICAgICAgIGV4Y2VwdCAoVHlwZUVycm9yLCBWYWx1ZUVycm9y',
        'KToKICAgICAgICAgICAgcmV0dXJuIEZhbHNlCgogICAgZGVmIF9fbmVfXyhzZWxmLCBvdGhlcik6',
        'CiAgICAgICAgcmV0dXJuIG5vdCBzZWxmLl9fZXFfXyhvdGhlcikKCiAgICBkZWYgX19vcl9fKHNl',
        'bGYsIG90aGVyKToKICAgICAgICByZXR1cm4gX0RpcnR5T3Ioc2VsZiwgb3RoZXIpCgogICAgZGVm',
        'IF9fYW5kX18oc2VsZiwgb3RoZXIpOgogICAgICAgIHJldHVybiBfRGlydHlBbmQoc2VsZiwgb3Ro',
        'ZXIpCgogICAgZGVmIF9faW52ZXJ0X18oc2VsZik6CiAgICAgICAgcmV0dXJuIF9EaXJ0eU5vdChz',
        'ZWxmKQoKICAgIF9faGFzaF9fID0gTm9uZQoKCmNsYXNzIF9EaXJ0eU9yKERpcnR5RXF1YWxzKToK',
        'ICAgIGRlZiBfX2luaXRfXyhzZWxmLCBhLCBiKToKICAgICAgICBzZWxmLmEsIHNlbGYuYiA9IGEs',
        'IGIKCiAgICBkZWYgZXF1YWxzKHNlbGYsIG90aGVyKToKICAgICAgICByZXR1cm4gc2VsZi5hID09',
        'IG90aGVyIG9yIHNlbGYuYiA9PSBvdGhlcgoKCmNsYXNzIF9EaXJ0eUFuZChEaXJ0eUVxdWFscyk6',
        'CiAgICBkZWYgX19pbml0X18oc2VsZiwgYSwgYik6CiAgICAgICAgc2VsZi5hLCBzZWxmLmIgPSBh',
        'LCBiCgogICAgZGVmIGVxdWFscyhzZWxmLCBvdGhlcik6CiAgICAgICAgcmV0dXJuIHNlbGYuYSA9',
        'PSBvdGhlciBhbmQgc2VsZi5iID09IG90aGVyCgoKY2xhc3MgX0RpcnR5Tm90KERpcnR5RXF1YWxz',
        'KToKICAgIGRlZiBfX2luaXRfXyhzZWxmLCBzdWJqZWN0KToKICAgICAgICBzZWxmLnN1YmplY3Qg',
        'PSBzdWJqZWN0CgogICAgZGVmIGVxdWFscyhzZWxmLCBvdGhlcik6CiAgICAgICAgcmV0dXJuIHNl',
        'bGYuc3ViamVjdCAhPSBvdGhlcgoKCmNsYXNzIElzRGljdChEaXJ0eUVxdWFscyk6CiAgICBkZWYg',
        'X19pbml0X18oc2VsZiwgKmV4cGVjdGVkX2FyZ3MsICoqZXhwZWN0ZWRfa3dhcmdzKToKICAgICAg',
        'ICBpZiBleHBlY3RlZF9rd2FyZ3M6CiAgICAgICAgICAgIGlmIGV4cGVjdGVkX2FyZ3M6CiAgICAg',
        'ICAgICAgICAgICByYWlzZSBUeXBlRXJyb3IoJ0lzRGljdCByZXF1aXJlcyBlaXRoZXIgYSBzaW5n',
        'bGUgYXJndW1lbnQgb3Iga3dhcmdzLCBub3QgYm90aCcpCiAgICAgICAgICAgIHNlbGYuZXhwZWN0',
        'ZWRfdmFsdWVzID0gZXhwZWN0ZWRfa3dhcmdzCiAgICAgICAgZWxpZiBub3QgZXhwZWN0ZWRfYXJn',
        'czoKICAgICAgICAgICAgc2VsZi5leHBlY3RlZF92YWx1ZXMgPSB7fQogICAgICAgIGVsaWYgbGVu',
        'KGV4cGVjdGVkX2FyZ3MpID09IDE6CiAgICAgICAgICAgIHNlbGYuZXhwZWN0ZWRfdmFsdWVzID0g',
        'ZXhwZWN0ZWRfYXJnc1swXQogICAgICAgIGVsc2U6CiAgICAgICAgICAgIHJhaXNlIFR5cGVFcnJv',
        'cihmJ0lzRGljdCBleHBlY3RlZCBhdCBtb3N0IDEgYXJndW1lbnQsIGdvdCB7bGVuKGV4cGVjdGVk',
        'X2FyZ3MpfScpCiAgICAgICAgaWYgbm90IGlzaW5zdGFuY2Uoc2VsZi5leHBlY3RlZF92YWx1ZXMs',
        'IGRpY3QpOgogICAgICAgICAgICByYWlzZSBUeXBlRXJyb3IoZidleHBlY3RlZF92YWx1ZXMgbXVz',
        'dCBiZSBhIGRpY3QsIGdvdCB7dHlwZShzZWxmLmV4cGVjdGVkX3ZhbHVlcyl9JykKICAgICAgICBz',
        'ZWxmLnN0cmljdCA9IEZhbHNlCiAgICAgICAgc2VsZi5wYXJ0aWFsID0gRmFsc2UKCiAgICBkZWYg',
        'c2V0dGluZ3Moc2VsZiwgKiwgc3RyaWN0PU5vbmUsIHBhcnRpYWw9Tm9uZSk6CiAgICAgICAgbmV3',
        'ID0gc2VsZi5fX2NsYXNzX18oc2VsZi5leHBlY3RlZF92YWx1ZXMpCiAgICAgICAgbmV3LnN0cmlj',
        'dCA9IHNlbGYuc3RyaWN0IGlmIHN0cmljdCBpcyBOb25lIGVsc2Ugc3RyaWN0CiAgICAgICAgbmV3',
        'LnBhcnRpYWwgPSBzZWxmLnBhcnRpYWwgaWYgcGFydGlhbCBpcyBOb25lIGVsc2UgcGFydGlhbAog',
        'ICAgICAgIHJldHVybiBuZXcKCiAgICBkZWYgZXF1YWxzKHNlbGYsIG90aGVyKToKICAgICAgICBp',
        'ZiBub3QgaXNpbnN0YW5jZShvdGhlciwgZGljdCk6CiAgICAgICAgICAgIHJldHVybiBGYWxzZQog',
        'ICAgICAgIGV4cGVjdGVkID0gc2VsZi5leHBlY3RlZF92YWx1ZXMKICAgICAgICBpZiBzZWxmLnBh',
        'cnRpYWw6CiAgICAgICAgICAgIG90aGVyID0ge2s6IHYgZm9yIGssIHYgaW4gb3RoZXIuaXRlbXMo',
        'KSBpZiBrIGluIGV4cGVjdGVkfQogICAgICAgIGlmIG90aGVyICE9IGV4cGVjdGVkOgogICAgICAg',
        'ICAgICByZXR1cm4gRmFsc2UKICAgICAgICBpZiBzZWxmLnN0cmljdCBhbmQgbGlzdChvdGhlci5r',
        'ZXlzKCkpICE9IGxpc3QoZXhwZWN0ZWQua2V5cygpKToKICAgICAgICAgICAgcmV0dXJuIEZhbHNl',
        'CiAgICAgICAgcmV0dXJuIFRydWUKCgpjbGFzcyBJc1BhcnRpYWxEaWN0KElzRGljdCk6CiAgICBk',
        'ZWYgX19pbml0X18oc2VsZiwgKmV4cGVjdGVkX2FyZ3MsICoqZXhwZWN0ZWRfa3dhcmdzKToKICAg',
        'ICAgICBzdXBlcigpLl9faW5pdF9fKCpleHBlY3RlZF9hcmdzLCAqKmV4cGVjdGVkX2t3YXJncykK',
        'ICAgICAgICBzZWxmLnBhcnRpYWwgPSBUcnVlCgoKY2xhc3MgSXNPbmVPZihEaXJ0eUVxdWFscyk6',
        'CiAgICBkZWYgX19pbml0X18oc2VsZiwgZXhwZWN0ZWRfdmFsdWUsICptb3JlX2V4cGVjdGVkX3Zh',
        'bHVlcyk6CiAgICAgICAgc2VsZi5leHBlY3RlZF92YWx1ZXMgPSAoZXhwZWN0ZWRfdmFsdWUsICpt',
        'b3JlX2V4cGVjdGVkX3ZhbHVlcykKCiAgICBkZWYgZXF1YWxzKHNlbGYsIG90aGVyKToKICAgICAg',
        'ICByZXR1cm4gYW55KG90aGVyID09IGUgZm9yIGUgaW4gc2VsZi5leHBlY3RlZF92YWx1ZXMpCgoK',
        'Y2xhc3MgSXNJbnQoRGlydHlFcXVhbHMpOgogICAgZGVmIF9faW5pdF9fKHNlbGYsICosIGd0PU5v',
        'bmUsIGx0PU5vbmUsIGdlPU5vbmUsIGxlPU5vbmUsICoqdW5zdXBwb3J0ZWQpOgogICAgICAgIGlm',
        'IHVuc3VwcG9ydGVkOgogICAgICAgICAgICByYWlzZSBOb3RJbXBsZW1lbnRlZEVycm9yKGYnSXNJ',
        'bnQgc3RhbmQtaW4gZG9lcyBub3QgaW1wbGVtZW50IHtzb3J0ZWQodW5zdXBwb3J0ZWQpfScpCiAg',
        'ICAgICAgc2VsZi5ndCwgc2VsZi5sdCwgc2VsZi5nZSwgc2VsZi5sZSA9IGd0LCBsdCwgZ2UsIGxl',
        'CgogICAgZGVmIGVxdWFscyhzZWxmLCBvdGhlcik6CiAgICAgICAgaWYgdHlwZShvdGhlcikgaXMg',
        'Ym9vbCBvciBub3QgaXNpbnN0YW5jZShvdGhlciwgaW50KToKICAgICAgICAgICAgcmV0dXJuIEZh',
        'bHNlCiAgICAgICAgcmV0dXJuICgoc2VsZi5ndCBpcyBOb25lIG9yIG90aGVyID4gc2VsZi5ndCkg',
        'YW5kIChzZWxmLmx0IGlzIE5vbmUgb3Igb3RoZXIgPCBzZWxmLmx0KQogICAgICAgICAgICAgICAg',
        'YW5kIChzZWxmLmdlIGlzIE5vbmUgb3Igb3RoZXIgPj0gc2VsZi5nZSkgYW5kIChzZWxmLmxlIGlz',
        'IE5vbmUgb3Igb3RoZXIgPD0gc2VsZi5sZSkpCgoKY2xhc3MgSXNTdHIoRGlydHlFcXVhbHMpOgog',
        'ICAgZGVmIF9faW5pdF9fKHNlbGYsICosIG1pbl9sZW5ndGg9Tm9uZSwgbWF4X2xlbmd0aD1Ob25l',
        'LCByZWdleD1Ob25lLCByZWdleF9mbGFncz0wLCAqKnVuc3VwcG9ydGVkKToKICAgICAgICBpZiB1',
        'bnN1cHBvcnRlZDoKICAgICAgICAgICAgcmFpc2UgTm90SW1wbGVtZW50ZWRFcnJvcihmJ0lzU3Ry',
        'IHN0YW5kLWluIGRvZXMgbm90IGltcGxlbWVudCB7c29ydGVkKHVuc3VwcG9ydGVkKX0nKQogICAg',
        'ICAgIHNlbGYubWluX2xlbmd0aCwgc2VsZi5tYXhfbGVuZ3RoLCBzZWxmLnJlZ2V4LCBzZWxmLnJl',
        'Z2V4X2ZsYWdzID0gbWluX2xlbmd0aCwgbWF4X2xlbmd0aCwgcmVnZXgsIHJlZ2V4X2ZsYWdzCgog',
        'ICAgZGVmIGVxdWFscyhzZWxmLCBvdGhlcik6CiAgICAgICAgaWYgbm90IGlzaW5zdGFuY2Uob3Ro',
        'ZXIsIHN0cik6CiAgICAgICAgICAgIHJldHVybiBGYWxzZQogICAgICAgIGlmIHNlbGYubWluX2xl',
        'bmd0aCBpcyBub3QgTm9uZSBhbmQgbGVuKG90aGVyKSA8IHNlbGYubWluX2xlbmd0aDoKICAgICAg',
        'ICAgICAgcmV0dXJuIEZhbHNlCiAgICAgICAgaWYgc2VsZi5tYXhfbGVuZ3RoIGlzIG5vdCBOb25l',
        'IGFuZCBsZW4ob3RoZXIpID4gc2VsZi5tYXhfbGVuZ3RoOgogICAgICAgICAgICByZXR1cm4gRmFs',
        'c2UKICAgICAgICByZXR1cm4gc2VsZi5yZWdleCBpcyBOb25lIG9yIHJlLmZ1bGxtYXRjaChzZWxm',
        'LnJlZ2V4LCBvdGhlciwgZmxhZ3M9c2VsZi5yZWdleF9mbGFncykgaXMgbm90IE5vbmUKCgpjbGFz',
        'cyBIYXNSZXByKERpcnR5RXF1YWxzKToKICAgIGRlZiBfX2luaXRfXyhzZWxmLCBleHBlY3RlZF9y',
        'ZXByKToKICAgICAgICBzZWxmLmV4cGVjdGVkX3JlcHIgPSBleHBlY3RlZF9yZXByCgogICAgZGVm',
        'IGVxdWFscyhzZWxmLCBvdGhlcik6CiAgICAgICAgcmV0dXJuIHNlbGYuZXhwZWN0ZWRfcmVwciA9',
        'PSByZXByKG90aGVyKQo=',
    ),
    'inline_snapshot.py': (
        'IiIiTWluaW1hbCBzdGFuZC1pbiBmb3IgdGhlIGBpbmxpbmUtc25hcHNob3RgIHRlc3QgZGVwZW5k',
        'ZW5jeSAoYW5hbHlzaXMgb25seTsgbm90IHBhcnQgb2YgYW55IHN1Ym1pc3Npb24pLgoKQSBjb21t',
        'aXR0ZWQgc25hcHNob3QgdGVzdCByZWFkcyBgYXNzZXJ0IHZhbHVlID09IHNuYXBzaG90KDxyZWNv',
        'cmRlZCB2YWx1ZT4pYC4gV2l0aCB0aGUgc25hcHNob3QgYWxyZWFkeSByZWNvcmRlZCwKdGhlIHJl',
        'YWwgbGlicmFyeSBjb21wYXJlcyBhZ2FpbnN0IHRoYXQgcmVjb3JkZWQgdmFsdWUsIHNvIHJldHVy',
        'bmluZyBpdCB1bmNoYW5nZWQga2VlcHMgdGhlIGFzc2VydGlvbiBlcXVhbGx5IHN0cmljdC4KIiIi',
        'Cgpmcm9tIHR5cGluZyBpbXBvcnQgQW55CgpTbmFwc2hvdCA9IEFueSAgIyB1c2VkIG9ubHkgYXMg',
        'YSB0eXBlIGFubm90YXRpb24gaW4gdGVzdCBoZWxwZXJzCgoKZGVmIHNuYXBzaG90KHZhbHVlPU5v',
        'bmUpOgogICAgcmV0dXJuIHZhbHVlCgoKY2xhc3MgSXM6CiAgICAiIiJBIGR5bmFtaWMgdmFsdWUg',
        'cGxhY2VkIGluc2lkZSBhIHNuYXBzaG90OiBlcXVhbCB0byB3aGF0ZXZlciBpdHMgd3JhcHBlZCB2',
        'YWx1ZSBlcXVhbHMuIiIiCgogICAgZGVmIF9faW5pdF9fKHNlbGYsIHZhbHVlKToKICAgICAgICBz',
        'ZWxmLnZhbHVlID0gdmFsdWUKCiAgICBkZWYgX19lcV9fKHNlbGYsIG90aGVyKToKICAgICAgICBy',
        'ZXR1cm4gc2VsZi52YWx1ZSA9PSBvdGhlcgoKICAgIGRlZiBfX25lX18oc2VsZiwgb3RoZXIpOgog',
        'ICAgICAgIHJldHVybiBub3Qgc2VsZi5fX2VxX18ob3RoZXIpCgogICAgX19oYXNoX18gPSBOb25l',
        'CgogICAgZGVmIF9fcmVwcl9fKHNlbGYpOgogICAgICAgIHJldHVybiByZXByKHNlbGYudmFsdWUp',
        'Cg==',
    ),
}
SHA256 = {
    'dirty_equals.py': 'c44e080e2e124b89d15297c28fb788f4c13fe4fb267ef9393dd224991aa69ff6',
    'inline_snapshot.py': 'fa54a248954e1abeb697eade32102c17c919f30564a9d481aa33c753b7dc21c7',
}


def importable(name):
    try:
        importlib.import_module(name)
        return True
    except Exception:
        return False


def main():
    missing = [name for name in sorted(PAYLOADS) if not importable(name[:-3])]
    if not missing:
        print(json.dumps({'status': 'ENVFIX_SKIPPED'}))
        return
    dest = sysconfig.get_paths()['purelib']
    installed, errors = [], []
    for name in missing:
        try:
            data = base64.b64decode(''.join(PAYLOADS[name]))
            if hashlib.sha256(data).hexdigest() != SHA256[name]:
                errors.append(name + ': sha256 mismatch')
                continue
            target = os.path.join(dest, name)
            part = target + '.part%d' % os.getpid()
            with open(part, 'wb') as handle:
                handle.write(data)
            os.replace(part, target)
            installed.append(name)
        except Exception as error:
            errors.append('%s: %s' % (name, error))
    importlib.invalidate_caches()
    verified = all(importable(name[:-3]) for name in sorted(PAYLOADS))
    status = 'ENVFIX_DONE' if verified and not errors else 'ENVFIX_FAILED'
    print(json.dumps({'status': status, 'installed': installed, 'verified': verified, 'errors': errors}))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:  # report, never crash: the episode goes on either way
        print(json.dumps({'status': 'ENVFIX_FAILED', 'errors': ['unexpected: %s' % error]}))
