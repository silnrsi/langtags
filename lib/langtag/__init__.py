#!/usr/bin/env python3
'''Langtags processing module

SYNOPSIS:

from langtag import lookup, langtag
t = lookup('en-Latn')
l = langtag('en-Latn')
'''

# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions
# are met:
# 1. Redistributions of source code must retain the above copyright
#    notice, this list of conditions and the following disclaimer.
# 2. Redistributions in binary form must reproduce the above copyright
#    notice, this list of conditions and the following disclaimer in the
#    documentation and/or other materials provided with the distribution.
# 3. Neither the name of the University nor the names of its contributors
#    may be used to endorse or promote products derived from this software
#    without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE REGENTS AND CONTRIBUTORS ``AS IS'' AND
# ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED.  IN NO EVENT SHALL THE REGENTS OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS
# OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
# HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
# LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY
# OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF
# SUCH DAMAGE.

import json, os, re
from collections import namedtuple

try:
    from cachingurl import CachedFile
except ModuleNotFoundError:
    from .cachingurl import CachedFile

try:
    FileNotFoundError
except NameError:
    FileNotFoundError = IOError

_dirlists = {}
def _dirlist(d):
    '''Returns a cached {lowercase name: name} of the files in directory d.
        LDML file names differ in case (be_TARASK.xml).'''
    if d not in _dirlists:
        try:
            _dirlists[d] = {f.lower(): f for f in os.listdir(d)}
        except OSError:
            _dirlists[d] = {}
    return _dirlists[d]

def _ldmlname(t):
    '''Returns the LDML file name for LangTag t, in CLDR case: en_Latn_GB,
        be_TARASK, eka_Latn_NG_x_ekajuk.'''
    parts = str(t).split("-")
    vs = set(t.vars or [])
    for i, p in enumerate(parts):
        if len(p) == 1:
            break           # extensions and private use keep their case
        if i > 0 and p in vs:
            parts[i] = p.upper()
    return "_".join(parts) + ".xml"

# From the IANA language subtag registry: grandfathered and redundant tags with
# a Preferred-Value, and deprecated regions. Keys are lower case.
_PREFERRED = {
    "art-lojban": "jbo", "en-gb-oed": "en-GB-oxendict", "i-ami": "ami", "i-bnn": "bnn",
    "i-hak": "hak", "i-klingon": "tlh", "i-lux": "lb", "i-navajo": "nv", "i-pwn": "pwn",
    "i-tao": "tao", "i-tay": "tay", "i-tsu": "tsu", "no-bok": "nb", "no-nyn": "nn",
    "sgn-be-fr": "sfb", "sgn-be-nl": "vgt", "sgn-ch-de": "sgg", "zh-guoyu": "cmn",
    "zh-hakka": "hak", "zh-min-nan": "nan", "zh-xiang": "hsn",
    "sgn-br": "bzs", "sgn-co": "csn", "sgn-de": "gsg", "sgn-dk": "dsl", "sgn-es": "ssp",
    "sgn-fr": "fsl", "sgn-gb": "bfi", "sgn-gr": "gss", "sgn-ie": "isg", "sgn-it": "ise",
    "sgn-jp": "jsl", "sgn-mx": "mfs", "sgn-ni": "ncs", "sgn-nl": "dse", "sgn-no": "nsl",
    "sgn-pt": "psr", "sgn-se": "swl", "sgn-us": "ase", "sgn-za": "sfs",
    "zh-cmn": "cmn", "zh-cmn-hans": "cmn-Hans", "zh-cmn-hant": "cmn-Hant",
    "zh-gan": "gan", "zh-wuu": "wuu"}
# Every grandfathered tag in the IANA registry, keyed by lower case. RFC 5646 closes
# this list: it never changes. The irregular ones do not fit the tag grammar.
_GRANDFATHERED = {t.lower(): t for t in (
    "art-lojban", "cel-gaulish", "en-GB-oed", "i-ami", "i-bnn", "i-default", "i-enochian",
    "i-hak", "i-klingon", "i-lux", "i-mingo", "i-navajo", "i-pwn", "i-tao", "i-tay", "i-tsu",
    "no-bok", "no-nyn", "sgn-BE-FR", "sgn-BE-NL", "sgn-CH-DE", "zh-guoyu", "zh-hakka",
    "zh-min", "zh-min-nan", "zh-xiang")}
# The private use language range qaa..qtz (RFC 5646 2.2.1), also fixed
_PRIVATELANG = re.compile(r"q[a-t][a-z]")
_REGIONALIAS = {"BU": "MM", "DD": "DE", "FX": "FR", "TP": "TL", "YD": "YE", "ZR": "CD"}
# UN M.49 codes that are valid BCP 47 region subtags
_M49 = set("001 002 003 005 009 011 013 014 015 017 018 019 021 029 030 034 035 039 "
           "053 054 057 061 142 143 145 150 151 154 155 202 419".split())
# languages with no defaults: any tag of them that is not stored is a tagset of its own
_NODEFAULTS = ("und", "mul")

class _Singleton(type):
    '''Manage singletons by fname parameter'''
    _instances = {}

    def __call__(cls, *args, **kwargs):
        key = tuple(str(kwargs[k]) if kwargs.get(k, None) is not None else None
                        for k in ('fname', 'useurl', 'cachedprefix'))
        if key not in cls._instances:
            cls._instances[key] = super(_Singleton, cls).__call__(*args, **kwargs)
        return cls._instances[key]

class LangTag(namedtuple('LangTag', ['lang', 'script', 'region', 'vars', 'ns'])):
    def __str__(self):
        '''Returns a parsable (by langtag) representation of the language tag.'''
        if self.lang in _GRANDFATHERED:     # in registry case
            return _GRANDFATHERED[self.lang]
        res = [self.lang.lower()] if self.lang else []
        if self.script:
            res.append(self.script.title())
        if self.region:
            res.append(self.region.upper())
        if self.vars:
            res.extend([x.lower() for x in self.vars])
        if self.ns:
            for k in sorted(self.ns.keys(), key=lambda x: (x == "x", x)):   # x- is always last
                res.extend([k.lower()] + self.ns[k])
        return "-".join(res)

    def __hash__(self):
        return hash(str(self))

    def matched(self, l):
        '''Is this langtag matched by l in that l may be less specified than this?
            Variants in l must be a subset of ours (in any order). Each extension
            in l must be in ours with the same subtags.'''
        for a in ('lang', 'script', 'region'):
            v = getattr(l, a)
            if v is not None and v != getattr(self, a):
                return False
        if l.vars and not set(l.vars) <= set(self.vars or []):
            return False
        if l.ns and any((self.ns or {}).get(k, None) != v for k, v in l.ns.items()):
            return False
        return True

    def test(self, fname=None, **kw):
        ''' Test for conformance (not existence in the database) of this language tag '''
        lts = LangTags(fname=fname, **kw)
        return lts.test(self)

    def copy(self, **kw):
        ''' Creates a new LangTag with the changed attributes given '''
        parms = [kw.get(a, getattr(self, a, None)) for a in self._fields]
        return self.__class__(*parms)


def langtag(s, strict=False):
    '''Parses string to make a LangTag named tuple with properties: lang, script,
       region, vars, ns. Extlangs result in the ext-lang being stored in the
       lang property. A tag with no language (a bare script or region, as Latn or
       419) is allowed unless strict. A private use only tag (x-foo) is always
       allowed. This may raise a SyntaxError'''
    tag = str(s).replace('_', '-').lower()
    if tag in _GRANDFATHERED:       # the whole tag is the language
        return LangTag(tag, None, None, None, None)
    bits = tag.split('-')
    if any(not re.fullmatch(r"[a-z0-9]{1,8}", b) for b in bits):
        raise SyntaxError(f"Malformed language tag {s}")
    curr = 0

    # lang component. A missing lang is allowed (e.g. a bare script or region)
    lang = None
    if re.fullmatch(r"[a-z]{2,3}|[a-z]{5,8}", bits[0]):
        lang = bits[0]
        curr += 1
        # up to 3 extlangs, only after a 2-3 letter language
        if len(lang) < 4:
            i = 0
            while i < 3 and curr < len(bits) and re.fullmatch(r"[a-z]{3}", bits[curr]):
                lang += "-" + bits[curr]
                curr += 1
                i += 1

    # script component
    script = None
    if curr < len(bits) and re.fullmatch(r"[a-z]{4}", bits[curr]):
        script = bits[curr].title()
        curr += 1

    # region component
    region = None
    if curr < len(bits) and re.fullmatch(r"[a-z]{2}|\d{3}", bits[curr]):
        region = bits[curr].upper()
        curr += 1

    # variants
    variants = []
    while curr < len(bits) and len(bits[curr]) > 1:
        if not re.fullmatch(r"[a-z0-9]{5,8}|\d[a-z0-9]{3}", bits[curr]):
            raise SyntaxError(f"Malformed subtag [{bits[curr]}] in {s}")
        if bits[curr] in variants:      # BCP47 strictly invalid not ill formed (RFC 5646 2.2.5)
            raise SyntaxError(f"Repeated variant [{bits[curr]}] in {s}")
        variants.append(bits[curr])
        curr += 1

    # extensions and private use. Everything after x- is private use.
    extensions = {}
    while curr < len(bits):
        ns = bits[curr]
        if ns in extensions:
            raise SyntaxError(f"Repeated extension [{ns}] in {s}")
        curr += 1
        start = curr
        if ns == "x":
            curr = len(bits)
        else:
            while curr < len(bits) and len(bits[curr]) > 1:
                curr += 1
        if curr == start:
            raise SyntaxError(f"Empty extension [{ns}] in {s}")
        extensions[ns] = bits[start:curr]

    if lang is None and script is None and region is None and not variants and 'x' not in extensions:
        raise SyntaxError(f"Malformed language tag {s}")
    if strict and lang is None and (script or region or variants or len(extensions) > 1
                                    or 'x' not in extensions):
        raise SyntaxError(f"No language in {s}")
    return LangTag(lang, script, region, (variants if len(variants) else None),
                    (extensions if len(extensions) else None))


class LangTags(metaclass=_Singleton):
    ''' Collection of TagSets searchable from a language tag string.

        Attributes:
            matchRegions: if True (default), matches a tag against all the regions
                          in the tagset. Otherwise only match against the
                          explicit tags in the tagset.'''

    matchRegions = True

    def __init__(self, fname=None, useurl=None, cachedprefix=None, **kw):
        '''fname is an optional langtags.json file'''
        self._tags = {}
        self._iso639s = {}
        self._info = {}
        self._regions = {}      # collect region names from json
        self._allscripts = set()
        self._allregions = set()
        self._allvariants = set()
        self._extralangs = set()
        self._xvals = set()        # (lang, x- subtags) used by some tagset
        self._bylang = {}       # lang -> list of tagsets, for region resolution
        self._phoncache = {}    # (base, variants) -> phonetic tagset
        self._langalias = {}    # language subtag -> language of the tagset using it
        self._rods = {}         # ROLV code -> tagsets with that rod (dialect tagsets)
        self._rolvs = {}        # ROLV code -> tagsets listing it in rolv (parents)
        self._hiscache = {}     # (parent, ROLV code) -> synthesised dialect tagset
        self._varcache = {}     # (tag, use639, matchRegions) -> derived tagset or None
        self._varsets = {}      # (base, variants) -> synthesised variant tagset
        self._synthcache = {}   # tag -> tagset for und, mul, qaa-qtz and x- only tags
        inf = None

        if fname is None:
            envpath = os.getenv("LANGTAGSPATH", None)
            if envpath is not None:
                fname = envpath
        if fname is not None:
            inf = open(fname)
        else:
            from importlib import resources

            def open_through_cache(srcpath=None):
                cachedltags = CachedFile('langtags.json',
                        url=useurl, 
                        srcpath=srcpath, 
                        prefix=cachedprefix or "langtag-LangTags",
                        stale_period=604800)    # One week
                return cachedltags.open(encoding="utf-8")

            if useurl is None:
                useurl = "https://ldml.api.sil.org/langtags.json"
            try:
                with resources.as_file(resources.files("langtag") / 'langtags.json') as srcpath:
                    inf = open_through_cache(srcpath)
            except FileNotFoundError:
                inf = open_through_cache()
        if inf is not None:
            for d in json.load(inf):
                self.addSet(d)
            inf.close()
            # ISO 639-3 forms of every tagset, using the language's code (on its
            # default tagset) where the tagset has none of its own
            for ts in set(self._tags.values()):
                d = self._tags.get(ts.full.lang, None)
                codes = {getattr(ts, '_iso639_3', None), getattr(d, '_iso639_3', None)} - {None, ts.full.lang}
                for c in codes:
                    for l in ts.allTags(use639=False):
                        if l.lang == ts.full.lang:
                            self._iso639s.setdefault(str(l._replace(lang=c)).lower(), ts)
            # languages used in tags that have no tagset of their own
            self._extralangs = set(l.lang for ts in self._tags.values()
                                    for l in ts.allTags(use639=False)) - set(self._tags.keys())
        else:
            raise IOError("Unable to load {}".format(fname))
        if 'conformance' in self._info:
            self._allregions.update(self._info['conformance'].get('regions', []))
            self._allscripts.update(self._info['conformance'].get('scripts', []))
            # valid language subtags with no tagset: collections, retired codes
            self._extralangs.update(self._info['conformance'].get('languages', []))
        # languages the data uses as extlang prefixes (zh in zh-yue, sgn in sgn-ase)
        self._extlangprefixes = set(l.split("-")[0] for l in self._tags
                                    if re.fullmatch(r"[a-z]{2,3}-[a-z]{3}", l))

    def addSet(self, d):
        '''Adds a TagSet to this collection'''
        t = d.get('tag', '')
        for k in ('variants', 'svariants'):
            self._allvariants.update(s for v in d.get(k, []) for s in v.split('-'))
        if t.startswith("_"):
            self._info[t[1:]] = d
        elif t != "":
            s = TagSet(**d)
            for l in s.allTags():
                if l.ns and 'x' in l.ns:
                    self._xvals.add((l.lang, tuple(l.ns['x'])))
            self._bylang.setdefault(s.full.lang, []).append(s)
            for c in str(d.get('rod', '')).split():
                if c.isdigit():
                    self._rods.setdefault(int(c), []).append(s)
            for c in d.get('rolv', []):
                if c.isdigit():
                    self._rolvs.setdefault(int(c), []).append(s)
            for l in s.allTags(use639=False):
                self._langalias.setdefault(l.lang, s.full.lang)
            for l in s.allTags(use639=False):
                self._tags[str(l).lower()] = s
                if l.vars:
                    self._allvariants.update(l.vars)
            if 'iso639_3' in d and d['iso639_3'] != s.lang:
                for l in s.allTags():
                    ll = l._replace(lang=d['iso639_3'])
                    self._iso639s[str(ll).lower()] = s
        r = d.get('region', '')
        self._allregions.add(r)
        self._allregions.update(d.get('regions', []))
        self._allscripts.add(d.get('script', ''))
        rn = d.get('regionname', '')
        if r != '' and rn != '':
            self._regions[r] = rn

    def test(self, lt):
        '''Conformance testing for a language tag: True if it is valid BCP 47,
            whether or not the database has a tagset for it.'''
        if lt.lang is None:         # only a private use tag (x-foo) is valid
            return lt.script is None and lt.region is None and lt.vars is None \
                    and lt.ns is not None and list(lt.ns.keys()) == ['x']
        if lt.lang in _GRANDFATHERED:
            return True
        if lt.lang not in self._tags and lt.lang not in self._extralangs \
                and not _PRIVATELANG.fullmatch(lt.lang):
            # prefix-extlang: the extlang is a known language and the data uses the
            # prefix for extlangs (sgn-yds: yds is listed, sgn-ase is a tag)
            p, _, e = lt.lang.partition("-")
            if not e or "-" in e or p not in self._extlangprefixes \
                    or (e not in self._tags and e not in self._extralangs):
                return False
        if lt.script is not None and lt.script not in self._allscripts:
            return False
        if lt.region is not None and lt.region not in self._allregions and lt.region not in _M49:
            return False
        if lt.vars is not None and any(v not in self._allvariants for v in lt.vars):
            return False
        return True

    def values(self):
        '''Return a list of all the tagsets in this LangTags'''
        return self._tags.values()

    def region(self, reg):
        '''Return the name of a region code'''
        return self._regions.get(reg, "")

    def _varslots(self, base, vs):
        '''Checks the variants vs against the base tagset and returns them in
            canonical order: language variant, then script or phonetic variant,
            then general purpose (global) variant. The order of vs does not matter.
            Also returns the set of slots used (0 variant, 1 svariant, 2 phonetic).
            Returns None if a variant is not allowed for base, there is more than one
            (s)variant or phonetic variant, or an svariant is used with a phonetic
            variant (a phonetic variant is its own script and orthography).
            A hyphenated entry, such as hepburn-heploc, is a compound variant whose
            subtags count as one variant.'''
        gvar = self._info.get('globalvar', {}).get('variants', [])
        pvar = self._info.get('phonvar', {}).get('variants', [])
        # (subtags, slot, order) where order places global variants last
        entries = [(e.split('-'), slot, slot) for slot, k in ((0, 'variants'), (1, 'svariants'))
                        for e in (getattr(base, k, None) or [])]
        entries += [([v], 0, 3) for v in gvar] + [([v], 2, 2) for v in pvar]
        entries.sort(key=lambda x: -len(x[0]))      # longest compound first
        rest = list(vs)
        slots = ([], [], [])
        for e, slot, order in entries:
            if all(s in rest for s in e):
                slots[slot].append((order, e))
                for s in e:
                    rest.remove(s)
        if rest or any(len(x) > 1 for x in slots) or (slots[1] and slots[2]):
            return None
        return [s for o, e in sorted(sum(slots, [])) for s in e], {i for i, x in enumerate(slots) if x}

    def get(self, ltname, default=None, use639=False, matchRegions=None, strict=False, **kw):
        '''Looks up a langtag string returning a TagSet or returns default [None].
            matchRegions overrides the matchRegions attribute for this lookup.
            Private use that is not recognised (an unknown x- value, or an x-HIS
            dialect code unknown for the language or ambiguous) is ignored, as
            RFC 4647 advises, unless strict is set, when the lookup fails.
            Extensions such as -t- and -u- are always ignored.'''
        if matchRegions is None:
            matchRegions = self.matchRegions
        s = str(ltname).lower().replace("_", "-")
        if s not in self._tags and s in _PREFERRED:
            s = _PREFERRED[s].lower()
        if s in self._tags:
            return self._tags[s]
        if use639 and s in self._iso639s:
            return self._iso639s[s]
        ckey = (s, bool(use639), bool(matchRegions), bool(strict))
        res = self._varcache.get(ckey, None)
        if res is None:
            res = self._derive(s, use639, matchRegions, strict)
            if res is None:
                return default
            # only cache hits, so junk queries don't grow it. Cache every tag of the
            # result so that each tag in a returned set looks up to the same object.
            self._varcache[ckey] = res
            for t in res.allTags(use639=False):
                self._varcache.setdefault((str(t).lower(),) + ckey[1:], res)
        return res

    def _lang(self, lang):
        '''The language whose tagsets a language subtag selects: itself if it has
            tagsets, else the language of the tagset using it as an alias.'''
        return lang if lang in self._bylang else self._langalias.get(lang, lang)

    def _lookupbase(self, l, use639, matchRegions):
        '''Finds a stored tagset for LangTag l (no variants beyond those stored).
            Exact match first. When matchRegions is set, a tag with a region R that
            is not stored resolves to the tagset for l without its region, if that
            lists R. Otherwise, the only tagset of the language (or alias) with
            the same variants and x- that has l's script (if given) and region (if
            given, as its region or, with matchRegions, in its regions). Several
            such tagsets is ambiguous: None.'''
        s = str(l).lower()
        res = self._tags.get(s, None)
        if res is None and use639:
            res = self._iso639s.get(s, None)
        if res is not None:
            return res
        r = l.region
        if r is not None and matchRegions:
            res = self._lookupbase(l._replace(region=None), use639, False)
            if res is not None and (r == res.region or r in res.regions):
                return res
        if l.script is not None or r is not None:
            # the tagset of the bare tag, if l only fills in its script and region
            # (ocm-Zzzz is the ocm tagset, ocm-Zzzz-XX-x-pallava)
            res = self._tags.get(str(l._replace(script=None, region=None)).lower(), None)
            if res is not None and (l.script is None or l.script == res.script) \
                    and (r is None or r == res.region or (matchRegions and r in res.regions)):
                return res
        x = (l.ns or {}).get('x')
        cands = [t for t in self._bylang.get(self._lang(l.lang), [])
                    if (t.full.vars or None) == (l.vars or None)
                        and (t.full.ns or {}).get('x') == x
                        and (l.script is None or t.script == l.script)
                        and (r is None or r == t.region or (matchRegions and r in t.regions))]
        return cands[0] if len(cands) == 1 else None

    def _rolvlookup(self, l, n, use639, matchRegions, strict):
        '''Finds the tagset for l whose private use is x-HIS<n> (after any x-
            dialect in l), a Registry of Language Variants code: the dialect
            tagset with that rod, else the tagset listing n in its rolv (a dialect
            using its parent's orthography), from which a dialect tagset with
            x-HIS<n> is synthesised. Candidates must have l's x- dialect, and
            variants that l has (the most such variants wins). The script, region
            and variants of l are kept, except that a dialect variant (from the
            tagset's variants) cannot be added: that is two dialects, and needs a
            tagset of its own. Returns None if n is unknown for the language or
            ambiguous.'''
        lang = self._lang(l.lang)
        px = (l.ns or {}).get('x', [])
        lvars = set(l.vars or [])
        for idx in (self._rods, self._rolvs):
            cands = [t for t in idx.get(n, []) if t.full.lang == lang
                        and set(t.full.vars or []) <= lvars]
            if idx is self._rolvs:
                cands = [t for t in cands if (t.full.ns or {}).get('x', []) == px]
            elif px:
                cands = [t for t in cands if (t.full.ns or {}).get('x', [])[:len(px)] == px]
            if cands:
                m = max(len(t.full.vars or []) for t in cands)
                cands = [t for t in cands if len(t.full.vars or []) == m]
            if l.script is not None:
                cands = [t for t in cands if t.script == l.script]
            if l.region is not None:
                cands = [t for t in cands if l.region == t.region or l.region in t.regions]
            if len(cands) > 1:
                # prefer the language's default tagset, else its default script
                d = self._lookupbase(l._replace(script=None, region=None, vars=None, ns=None), use639, False)
                if d in cands:
                    cands = [d]
                elif d is not None:
                    cands = [t for t in cands if t.script == d.script] or cands
            if len(cands) > 1:
                return None         # ambiguous
            if cands:
                t = cands[0]
                extra = [v for v in (l.vars or []) if v not in (t.full.vars or [])]
                dialects = {s for e in (getattr(t, 'variants', None) or []) for s in e.split('-')}
                if any(v in dialects for v in extra):
                    return None     # a dialect variant and a ROLV dialect: two dialects
                vs = (t.full.vars or []) + extra
                q = t.full._replace(region=l.region or t.full.region, vars=vs or None)
                res = self.get(str(q), None, use639=use639, matchRegions=matchRegions, strict=strict)
                if res is None or idx is self._rods:
                    return res
                key = (id(res), n)      # one object per dialect
                if key not in self._hiscache:
                    # a stored dialect with this code (in another script) owns the
                    # script-less forms
                    clash = any(t.full.lang == lang for t in self._rods.get(n, []))
                    self._hiscache[key] = res._make_dialect(n, needscript=clash)
                return self._hiscache[key]
        return None

    def _synthfor(self, l, base):
        '''A tagset for a tag of a language with no defaults. The script and
            region must exist and the variants must be ones base (the stored
            tagset of the language, if any) can take. A phonetic variant implies
            Latn. Private use other than a recognised x- dialect is not allowed:
            x-HIS<n> is not a dialect of anything here.'''
        if l.script is not None and l.script not in self._allscripts:
            return None
        if l.region is not None and l.region not in self._allregions and l.region not in _M49:
            return None
        x = (l.ns or {}).get('x', [])
        if any(re.fullmatch(r"his\d{1,5}", v) for v in x):
            return None
        if not l.vars:
            return self._synth(l)
        vs = self._varslots(base, l.vars)
        if vs is None:
            return None
        vs, used = vs
        res = l._replace(vars=vs)
        if 2 in used:
            if l.script not in (None, "Latn"):
                return None
            res = res._replace(script="Latn")
        return self._synth(res, [l._replace(vars=vs)])

    def _synth(self, l, alts=()):
        '''A tagset of its own for a tag with no defaults (und, mul, qaa-qtz, a
            private use only tag): exactly what the tag says. One object per tag.'''
        def norm(t):
            x = (t.ns or {}).get('x')
            return t._replace(ns={'x': x} if x else None)
        l = norm(l)
        k = str(l).lower()
        res = self._synthcache.get(k, None)
        if res is None:
            tags = [str(norm(t)) for t in alts if norm(t) != l]
            tag = min([str(l)] + tags, key=len)
            res = TagSet(tag=tag, full=str(l), windows=str(l), sldr=False,
                         tags=[t for t in tags if t != tag] + ([str(l)] if tag != str(l) else []))
            for t in res.allTags(use639=False):
                self._synthcache.setdefault(str(t).lower(), res)
        return res

    def _derive(self, s, use639, matchRegions, strict=False):
        '''Finds a tagset for a tag not directly in the database, by removing
            variants or regions. Returns None if not found.'''
        try:
            l = langtag(s)
        except SyntaxError:
            return None
        def again(t):
            return self.get(str(t), None, use639=use639, matchRegions=matchRegions, strict=strict)
        if l.lang is None:
            if strict:
                return None
            if l.script is None and l.region is None and not l.vars:
                return self._synth(l) if l.ns and 'x' in l.ns else None
            return again(l._replace(lang="und"))    # Latn is und-Latn
        if l.region == "ZZ" or l.region in _REGIONALIAS:   # unknown or deprecated region
            return again(l._replace(region=_REGIONALIAS.get(l.region, None)))
        if l.lang in _NODEFAULTS or re.fullmatch(r"q[a-t][a-z]", l.lang):
            return self._synthfor(l, self._tags.get(l.lang, None))
        if l.ns:
            x = l.ns.get('x', [])
            # x-HIS<n>: a Registry of Language Variants dialect code, first in the
            # private use or after a recognised x- dialect
            his = [i for i, v in enumerate(x) if re.fullmatch(r"his\d{1,5}", v)]
            if len(his) > 1:
                return None         # one ROLV dialect at most
            hi = his[0] if his else None
            if hi is not None and hi > 0 and (l.lang, tuple(x[:hi])) not in self._xvals:
                hi = None
            if hi is not None:
                n = int(x[hi][3:])
                res = None if strict and len(x) > hi + 1 else \
                        self._rolvlookup(l._replace(ns={'x': x[:hi]} if hi else None), n, use639, matchRegions, strict)
                if res is not None or strict:
                    return res
                if n in self._rods or n in self._rolvs:
                    return None     # another language's (or an ambiguous) code is always an error
            # Extensions and unrecognised private use do not select a tagset
            # (RFC 4647 4.1). Keep the longest recognised x- prefix, if any.
            while x and (l.lang, tuple(x)) not in self._xvals:
                x = x[:-1]
            if strict and x != l.ns.get('x', []):
                return None
            ns = {'x': list(x)} if x else None
            if ns != l.ns:
                return self.get(str(l._replace(ns=ns)), None, use639=use639, matchRegions=matchRegions, strict=strict)
        if l.vars is None:
            return self._lookupbase(l, use639, matchRegions)
        pvar = self._info.get('phonvar', {}).get('variants', [])
        isphon = any(v in pvar for v in l.vars)
        if isphon and l.script not in (None, "Latn"):
            return None         # a phonetic variant implies Latn
        res = self._lookupbase(l, use639, matchRegions)     # e.g. ca-AD-valencia by region
        if res is not None:
            return res
        # Check the variants against the base tagset. Only ca-valencia and sl-rozaj
        # are stored variant tagsets, so at most one variant is kept in the base.
        for keep in [None] + [[v] for v in l.vars]:
            rest = [v for v in l.vars if keep is None or v not in keep]
            lk = l._replace(vars=keep)
            if isphon:
                res = self._phonetic(lk, rest, use639)
                if res is not None:
                    return res
                continue
            base = self._lookupbase(lk, use639, matchRegions)
            vs = None if base is None else self._varslots(base, rest)
            if vs is not None:
                key = (id(base), tuple(vs[0]))     # one object per variant set
                if key not in self._varsets:
                    self._varsets[key] = base._make_variant(*vs)
                return self._varsets[key]
        if not isphon and l.script is None:
            # variants offered only by tagsets of one script imply that script:
            # hepburn is on ja-Latn, so ja-hepburn is ja-Latn-hepburn
            x = (l.ns or {}).get('x')
            scripts = set()
            for t in self._bylang.get(self._lang(l.lang), []):
                if (t.full.ns or {}).get('x') != x:
                    continue
                for keep in [None] + [[v] for v in l.vars]:
                    if (t.full.vars or None) == keep and \
                            self._varslots(t, [v for v in l.vars if keep is None or v not in keep]) is not None:
                        scripts.add(t.script)
            if len(scripts) == 1:
                return again(l._replace(script=scripts.pop()))
        return None

    def _phongroup(self, l, use639):
        '''Returns the tagsets of the language and dialect of l (its language,
            stored variants and x-), whatever their script and region. The bare tag
            may be stored in a tagset with a dialect (onw is onw-Copt-SD-x-olnubian)
            and the language may be an alias used in another tagset (emk in man).'''
        b = str(l._replace(script=None, region=None)).lower()
        ts = self._tags.get(b, None) or (self._iso639s.get(b, None) if use639 else None)
        if ts is not None:
            lang, vs, x = ts.full.lang, ts.full.vars, (ts.full.ns or {}).get('x')
        else:
            lang, vs, x = self._langalias.get(l.lang, l.lang), l.vars, (l.ns or {}).get('x')
        return [t for t in self._bylang.get(lang, [])
                    if (t.full.vars or None) == (vs or None) and (t.full.ns or {}).get('x') == x]

    def _phonetic(self, l, vs, use639):
        '''Returns the phonetic tagset for l (without its phonetic variant) with
            the variants vs. Its base is the one tagset of the language and dialect
            without nophonvars, in Latin script. The set covers every region of the
            language and dialect, since a phonetic variant is about the language,
            not the locale.'''
        group = self._phongroup(l, use639)
        free = [t for t in group if not getattr(t, 'nophonvars', False)]
        if len(free) != 1:
            return None         # data error if more than one
        base = free[0]
        vs = self._varslots(base, vs)
        if vs is None:
            return None
        vs, used = vs
        regions = set()
        for t in group:
            regions.update(t.regions)
            regions.add(t.region)
        key = (id(base), tuple(vs))     # one object per phonetic set
        res = self._phoncache.get(key, None)
        if res is None:
            res = self._phoncache[key] = base._make_phonetic(vs, used, regions)
        if l.region is not None and l.region != res.region and l.region not in res.regions:
            return None
        return res

    def __getitem__(self, s):
        '''Implements aTag[s] using get(). Raises KeyError if the tag is missing.'''
        res = self.get(s)
        if res is None:
            raise KeyError(s)
        return res

    def __contains__(self, s):
        res = self.get(s)
        return res is not None

def lookup(lt, default=None, fname=None, matchRegions=True, **kw):
    ''' Looks up a language tag by name in a language tags database. Returns a
        TagSet() containing the given language tag.
        Parameters:
            default         Default value to return, if None raise KeyError on fail
            fname:          A specific language tags json databse to load
            matchRegions:   If True, lookup will match a language tag with a region
                            to a TagSet if the region is in the list of extra
                            regions in the TagSet. Default True. If False only
                            match against the explicit tags in the tagset.
            use639          If True, also match against iso639-3 codes not in BCP47.'''
    lts = LangTags(fname=fname, **kw)
    res = lts.get(str(lt), default=default, matchRegions=matchRegions, **kw)
    if res is None:
        raise KeyError(lt)
    return res

def tagsets(sort='tag', fname=None, **kw):
    ''' Return a list of all the tagsets in the database.
        Parameters:
            sort    Sorts by the given attribute falling back to fulltag.
                    Can be set to False or None or empty to return unsorted.
            fname   A specific language tags json database to load '''
    lts = LangTags(fname=fname, **kw)
    if sort is None or sort is False or sort == '':
        return list(set(lts._tags.values()))
    return list(sorted(set(lts._tags.values()), key=lambda x: str(getattr(x, sort, getattr(x, 'full', '')))))

class TagSet:
    ''' Represents tag set from the json file with same attributes as fields
        .tag = shortest/preferred tag, .full = maximal tag.
        This class has LangTag behaviour in that a tagset has the attributes
        of a LangTag based on the maximal tag (falling back to .tag).
        The .tag, .full and elements of the .tags list are all converted to
        LangTag objects'''

    def __init__(self, **kw):
        '''Create a TagSet and fill in its data properties'''
        self.tags = []
        self.regions = []
        self._allkeys = []
        for k, v in kw.items():
            if k in ("iso639_3", "region", "script"):
                k = "_" + k
            setattr(self, k, v)
            self._allkeys.append(k)
        self.tag = langtag(getattr(self, 'tag', ""))
        full = getattr(self, 'full', None)
        self.full = langtag(full) if full else self.tag
        self.tags = [langtag(s) for s in self.tags]

    def __str__(self):
        '''Returns tag as a str'''
        return str(self._full())

    def __repr__(self):
        return str(self.__class__.__name__)+"(" + ", ".join('{}="{}"'.format(k, " ".join(str(x) for x in v) if isinstance(v, list) else v) for k, v in self.asdict().items()) + ")"

    def __hash__(self):
        '''Hashes the identifying features of this tagset'''
        return hash(self.tag) + hash(self.full)

    def _full(self):
        return self.full

    @property
    def lang(self):
        '''Returns the language component of the full tag. Falling back to the tag'''
        return self._full().lang

    @property
    def script(self):
        '''Returns the script component of the full tag. Falling back to the tag'''
        return self._full().script

    @property
    def region(self):
        '''Returns the region component of the full tag. Falling back to the tag'''
        return self._full().region

    @property
    def vars(self):
        '''Returns the vars component of the full tag. Falling back to the tag'''
        return self._full().vars

    @property
    def ns(self):
        '''Returns the ns component of the full tag. Falling back to the tag'''
        return self._full().ns

    @property
    def iso639_3(self):
        '''Returns the iso639-3 of the language for the tagset, whether or not
            specified in the json file.'''
        return getattr(self, "_iso639_3", self.lang)

    def asSldr(self):
        ''' Returns what an SLDR filename would be for this langtag. Working around
            Microsoft filename problems.'''
        res = str(self.tag).replace("-", "_")
        if res in ('aux', 'con', 'nul', 'prn'):
            res += "_" + self.full.script.title()
        return res + ".xml"

    def sldrFile(self, ltag=None, path=None, exists=None):
        ''' Returns the LDML file for a locale of this tagset. ltag is the tag that
            was looked up (e.g. en-BM, which gives the en-GB tagset); its region
            selects the locale. Without a way to test which files exist, only the
            tagset's base locale file name can be known (en_GB.xml), or None if it
            has no SLDR data. Otherwise returns the first existing file for: the
            requested locale, then the tagset's base locale, then (for a
            synthesised variant set) its base tagset's.
                path    the root of an SLDR tree (files under initial letter
                        directories) or a CLDR main directory. Returns a path.
                exists  a function called with a candidate file name, such as
                        en_BM.xml or be_TARASK.xml (CLDR case), returning True if
                        it exists. Returns that name. '''
        base = getattr(self, '_base', None)
        if path is not None:
            def found(n):
                for d in (os.path.join(path, n[0].lower()), path):
                    f = _dirlist(d).get(n.lower(), None)
                    if f is not None:
                        return os.path.join(d, f)
        elif exists is not None:
            def found(n):
                return n if exists(n) else None
        elif base is not None:
            return base.sldrFile(ltag)
        else:
            return self.asSldr() if getattr(self, 'sldr', False) else None
        if isinstance(ltag, str):
            ltag = langtag(ltag)
        forms = sorted(set([self.tag, self.full] + self.tags), key=lambda t: (len(str(t)), str(t)))
        names = []
        if ltag is not None and ltag.region is not None:
            names += [t._replace(region=ltag.region) for t in forms]
        names += forms
        for n in names:
            f = found(_ldmlname(n))
            if f is not None:
                return f
        if base is not None:
            return base.sldrFile(ltag, path, exists)
        return None

    def __lt__(self, other):
        return str(self) < str(other)

    def asdict(self, format=None, **kw):
        '''Returns all data properties as a dict. Set format to process each element.
            Other kw values are used to initialise the dictionary with default values
            for missing properties.'''
        for k in self._allkeys:
            v = getattr(self, k)
            if format is not None:
                if isinstance(v, list):
                    v = list(map(format, v))
                else:
                    v = format(v)
            kw[k[1:] if k.startswith("_") else k] = v
        return kw

    def _isin(self, l):
        '''Is the given langtag specified as one of the tags in this set'''
        s = str(l)
        return s == str(self.tag) or s == str(self.full) or s in map(str, self.tags)

    def __contains__(self, l):
        '''Is LangTag l one that this tagset contains? This includes the extra
            regions supported. As in `l in lt`'''
        if self._isin(l):
            return True
        if l.region and l.region in self.regions:
            nr = l._replace(region=None)
            if self._isin(nr):
                return True
        return False

    def matched(self, l):
        '''Returns whether this tagset is matched by l, given l may be less
            specified than this tagset.'''
        if self.full.matched(l):
            return True
        return any(t.matched(l) for t in self.tags)

    def match639(self, l):
        '''Test this langtag against the iso639_3 field for language'''
        if l.lang == getattr(self, '_iso639_3', ""):
            t = l._replace(lang=self.tag.lang)
            return self.matched(t)
        return False

    def allTags(self, use639=True):
        '''Returns a list of all the LangTags in this set, as LangTag objects.
            Not necessarily every tag that matches is included. But all the
            tags excluding those with regions in the .regions list of extra
            regions matched by this TagSet. This includes ISO639-3 equivalents.'''
        res = [self.tag, self.full]
        res.extend(self.tags)
        if use639:
            i639 = getattr(self, '_iso639_3', self.tag.lang)
            if i639 != self.tag.lang:
                res.extend([l._replace(lang=i639) for l in res])
        return res

    def _synthesised(self, d, vs, used, script=None):
        '''Adjusts the fields of a set synthesised from this one with variants vs
            using the given slots: windows gains the variants (and script),
            sldr is unknown so False, and a used slot no longer offers variants.
            A set with an svariant or phonetic variant cannot take a phonetic variant.'''
        w = langtag(self.windows)
        d['windows'] = str(w._replace(script=script or w.script, vars=(w.vars or []) + list(vs)))
        d['sldr'] = False
        if 0 in used:
            d.pop('variants', None)
        if 1 in used or 2 in used:
            d.pop('svariants', None)
            d['nophonvars'] = True
        res = TagSet(**d)
        if not 2 in used:
            res._base = self    # a variant's locale data falls back to its base
        return res

    def _make_dialect(self, n, needscript=False):
        '''Return a dialect tagset based on this one for the ROLV code n, with
            x-HIS<n> (five digits) added to its tags. The dialect uses this
            tagset's orthography, so its locale data falls back to this one.
            needscript keeps only the tags with a script.'''
        d = dict([(k, getattr(self, k, None)) for k in self._allkeys])
        code = "{:05d}".format(n)
        def dial(t):
            ns = dict(t.ns or {})
            ns['x'] = list(ns.get('x', [])) + ['his' + code]
            return t._replace(ns=ns)
        forms = [dial(t) for t in [self.tag] + self.tags]
        d['full'] = dial(self.full)
        if needscript:
            forms = [t for t in forms if t.script is not None] or [d['full']]
        d['tag'] = min(forms, key=lambda t: len(str(t)))
        d['tags'] = [t for t in forms if t != d['tag'] and t != d['full']]
        d['windows'] = str(dial(langtag(self.windows)))
        d['sldr'] = False
        d['rod'] = code
        d.pop('rolv', None)
        res = TagSet(**d)
        res._base = self
        return res

    def _make_variant(self, vs, used):
        '''Return a copy tagset changing all tags to add the variants vs, which
            use the given slots.'''
        d = dict([(k, getattr(self, k, None)) for k in self._allkeys])
        for k in ('tag', 'full'):
            if k in d:
                d[k] = d[k]._replace(vars=(d[k].vars or []) + list(vs))
        d['tags'] = [t._replace(vars=(t.vars or []) + list(vs)) for t in self.tags]
        return self._synthesised(d, vs, used)

    def _make_phonetic(self, vs, used, regions):
        '''Return a phonetic tagset based on this one: Latin script, with the
            variants vs (in canonical order, using the given slots) and the given
            regions. Each tag gives a form without a script and one with Latn.'''
        d = dict([(k, getattr(self, k, None)) for k in self._allkeys])
        def phon(t, script):
            return t._replace(script=script, vars=(t.vars or []) + list(vs))
        tags = []
        for t in [self.tag, self.full] + self.tags:
            for s in (None, "Latn"):
                p = phon(t, s)
                if p not in tags:
                    tags.append(p)
        d['tag'] = min(tags, key=lambda t: len(str(t)))     # shortest form
        d['full'] = phon(self.full, "Latn")
        d['tags'] = [t for t in tags if t != d['tag'] and t != d['full']]
        d['_script'] = "Latn"
        d['regions'] = sorted(r for r in regions if r and r != self.region)
        if self.script != "Latn":
            # names are about the language; local names and the suppressed
            # script are about the native script
            for k in ('localname', 'localnames', 'suppress'):
                d.pop(k, None)
            if 'latnnames' in d:
                d['localnames'] = d.pop('latnnames')
        return self._synthesised(d, vs, used, script=None if self.script == "Latn" else "Latn")

    def newFull(self, newfull):
        '''Returns a new tagset but with a different fulltag'''
        d = dict([(k, getattr(self, k, None)) for k in self._allkeys])
        if self.script is not None and newfull.script is not None:
            d['_script'] = newfull.script
        d['full'] = LangTag(lang = newfull.lang or self.full.lang,
                        script = newfull.script or self.full.script,
                        region = newfull.region or self.full.region,
                        vars = newfull.vars,
                        ns = newfull.ns)
        d['tag'] = LangTag(lang = newfull.lang,
                        script = (newfull.script or self.tag.script) if self.tag.script is not None else None,
                        region = (newfull.region or self.tag.region) if self.tag.region is not None else None,
                        vars = newfull.vars,
                        ns = newfull.ns)
        d['tags'] = [LangTag(lang = t.lang,
                            script = (newfull.script or t.script) if t.script is not None else None,
                            region = (newfull.region or t.region) if t.region is not None else None,
                            vars = newfull.vars,
                            ns = newfull.ns) for t in d['tags']]
        if newfull.script is not None and self.script is not None and newfull.script != self.script:
            if newfull.script == "Latn" and 'latnnames' in d:
                d['localnames'] = d.pop('latnnames')
            elif 'localnames' in d:
                del d['localnames']
            for a in ('names', 'name', 'localname'):
                d.pop(a, None)
        return TagSet(**d)
        

if __name__ == "__main__":
    for t in ('en-Latn-fonipa-simple', 'aal-NG', 'bal-fonipa', 'th-fonipa'):
        try:
            print("Simply, {} = {}".format(t, lookup(t)))
        except KeyError:
            print("With regions, {} = {}".format(t, lookup(t, matchRegions=True)))
