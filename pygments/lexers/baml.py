"""
    pygments.lexers.baml
    ~~~~~~~~~~~~~~~~~~~~

    Lexer for BAML.

    :copyright: Copyright 2006-present by the Pygments team, see AUTHORS.
    :license: BSD, see LICENSE for details.
"""

import re

from pygments.lexer import RegexLexer, bygroups, include, words
from pygments.token import (
    Comment, Keyword, Name, Number, Operator, Punctuation, String,
    Whitespace,
)

__all__ = ['BamlLexer']

# An identifier as the BAML lexer defines its `Word` token: the first
# character is a letter or underscore, continuation characters add digits
# and hyphens (so `gpt-4o` is a single identifier).  Identifier segments may
# be joined by `$` (`ExtractResume$render_prompt`), and a leading `$` marks
# the special $-prefixed form (`$stream`).
_IDENT = r'\$?[A-Za-z_][A-Za-z0-9_-]*(?:\$[A-Za-z_][A-Za-z0-9_-]*)*'

# Keywords are plain words, but identifiers may contain hyphens and
# $-joined segments, so a keyword match must not be followed by an
# identifier continuation character (`catch-all-handler` and `for$each` are
# identifiers, not keywords plus trailing junk).
_KW_SUFFIX = r'(?![\w$-])'

# Raw strings (`#"..."#` through `########"..."########`) and backtick
# strings (`` ` `` through ```` ``` ````) use a balanced run of delimiters.
# The lexer allows any count; 8 hashes and 3 backticks cover every
# realistic string, mirroring the other BAML grammar ports.
_MAX_HASHES = 8
_MAX_TICKS = 3


class BamlLexer(RegexLexer):
    """
    Lexer for the BAML language (BoundaryML).
    """

    name = 'BAML'
    aliases = ['baml']
    filenames = ['*.baml']
    mimetypes = []
    url = 'https://boundaryml.com'
    version_added = '2.21'

    flags = re.MULTILINE

    tokens = {
        'root': [
            include('expressions'),
            (r'[{}]', Punctuation),
        ],

        'expressions': [
            (r'\s+', Whitespace),

            # Comments.
            (r'//.*$', Comment.Single),
            (r'/\*[\s\S]*?\*/', Comment.Multiline),

            # Raw strings: #"..."#, ##"..."##, ... (longest opener first).
            # Prompt bodies live in these, so Jinja template markup
            # ({{ ... }}, {% ... %}, {# ... #}) is recognized inside.
            *[('#' * n + '"', String, 'raw-string-%d' % n)
              for n in range(_MAX_HASHES, 0, -1)],

            # Byte strings: b"..." with \xHH escapes.
            (r'(b)(")', bygroups(String.Affix, String.Double),
             'byte-string'),

            # Backtick strings: `...`, ``...``, ```...``` with ${ ... }
            # interpolation.  A delimiter run is pinned to its exact
            # length, so a shorter tick run inside is string content.
            *[(r'(?<!`)`{%d}(?!`)' % n, String.Backtick,
               'backtick-string-%d' % n)
              for n in range(_MAX_TICKS, 0, -1)],

            # Plain double-quoted strings.  Quoted prompt bodies also
            # carry Jinja markup, which is recognized in the string state.
            (r'"', String.Double, 'double-string'),

            # Declarations: the introducing keyword plus the declared name.
            (r'(function|template_string)(\s+)(' + _IDENT + r')',
             bygroups(Keyword.Declaration, Whitespace, Name.Function)),
            (r'(class|enum|interface|type)(\s+)(' + _IDENT + r')',
             bygroups(Keyword.Declaration, Whitespace, Name.Class)),
            # client<llm> Name { ... }
            (r'(client)(\s*)(<)(\s*)(' + _IDENT + r')(\s*)(>)(\s*)('
             + _IDENT + r')',
             bygroups(Keyword.Declaration, Whitespace, Punctuation,
                      Whitespace, Keyword.Type, Whitespace, Punctuation,
                      Whitespace, Name.Class)),
            (r'(client|generator|retry_policy|test|testset)(\s+)('
             + _IDENT + r')(?=\s*\{)',
             bygroups(Keyword.Declaration, Whitespace, Name.Class)),

            # Keywords, split by role.
            (words((
                'class', 'enum', 'interface', 'implements', 'implement',
                'extends', 'requires', 'function', 'client', 'generator',
                'test', 'testset', 'retry_policy', 'template_string',
                'type_builder', 'type', 'let', 'const',
            ), suffix=_KW_SUFFIX), Keyword.Declaration),
            (words((
                'if', 'else', 'for', 'while', 'break', 'continue',
                'return', 'throw', 'match', 'catch', 'catch_all', 'defer',
                'watch', 'dynamic',
            ), suffix=_KW_SUFFIX), Keyword),
            (words((
                'in', 'is', 'as', 'instanceof', 'throws', 'spawn', 'await',
                'with',
            ), suffix=_KW_SUFFIX), Operator.Word),

            # Builtin primitive types.
            (words((
                'int', 'float', 'bigint', 'string', 'bool', 'image',
                'audio', 'map', 'json', 'unknown', 'never', 'Self',
            ), suffix=_KW_SUFFIX), Keyword.Type),

            # Literal constants.
            (words(('true', 'false', 'null'), suffix=_KW_SUFFIX),
             Keyword.Constant),

            # Builtin names: env.VAR environment references, the reserved
            # root namespaces, and self / the wildcard.
            (r'(env)(\.)(' + _IDENT + r')',
             bygroups(Name.Builtin, Punctuation, Name.Constant)),
            (words(('env', 'root', 'baml'), suffix=_KW_SUFFIX),
             Name.Builtin),
            (words(('self', '_'), suffix=_KW_SUFFIX), Name.Builtin.Pseudo),

            # Field attributes @alias(...) / @stream.done and block
            # attributes @@dynamic / @@alias(...); dotted paths are part
            # of the attribute name.
            (r'@@?' + _IDENT + r'(?:\.' + _IDENT + r')*', Name.Decorator),

            # Numbers: bigint (42n) before float (1.5, 1e10, 1.5e-3)
            # before integer, mirroring the lexer's ordering.  There are
            # no hex literals and no leading-dot floats in BAML.
            (r'\d+n', Number.Integer.Long),
            (r'\d+(?:\.\d+)?[eE][+-]?\d+', Number.Float),
            (r'\d+\.\d+', Number.Float),
            (r'\d+', Number.Integer),

            # Operators.
            (r'\.\.\.|\.\.|\?\.|\?\?|=>|->|<<=|>>=|[-+*/%&|^]=|[=!<>]=|'
             r'<<|>>|&&|\|\||\+\+|--|[-+*/%<>=!&|^~?]', Operator),

            # Punctuation.
            (r'[()\[\],;:.$#@]', Punctuation),

            # Identifiers.
            (_IDENT, Name),
        ],

        # ${ ... } interpolation inside backtick strings.  The interpolated
        # expression may itself contain braces (`${if ok { "x" } else
        # { "y" }}`), so nested braces are tracked and only the balancing
        # `}` closes the interpolation.
        'interpolation': [
            (r'\}', String.Interpol, '#pop'),
            (r'\{', Punctuation, 'interpolation-braces'),
            # Bare interpolation controls: ${else} / ${endif} / ${endfor}.
            (words(('endif', 'endfor'), suffix=_KW_SUFFIX), Keyword),
            include('expressions'),
        ],
        'interpolation-braces': [
            (r'\{', Punctuation, '#push'),
            (r'\}', Punctuation, '#pop'),
            include('expressions'),
        ],

        # Jinja template markup inside prompt / template_string bodies.
        'jinja': [
            (r'\s+', Whitespace),
            (r'"[^"]*"', String.Double),
            (r"'[^']*'", String.Single),
            (words((
                'for', 'endfor', 'if', 'elif', 'else', 'endif', 'in',
                'set', 'and', 'or', 'not', 'filter', 'endfilter', 'macro',
                'endmacro', 'raw', 'endraw',
            ), suffix=r'\b'), Keyword),
            (words(('true', 'false', 'null'), suffix=r'\b'),
             Keyword.Constant),
            (words(('ctx', 'env', '_'), suffix=r'\b'), Name.Builtin),
            (r'\d+(?:\.\d+)?', Number),
            (r'[-+*/%=<>!|~]', Operator),
            (r'[,.:()\[\]]', Punctuation),
            (r'[\w-]+', Name),
        ],
        'jinja-expression': [
            (r'\}\}', String.Interpol, '#pop'),
            include('jinja'),
        ],
        'jinja-statement': [
            (r'%\}', Comment.Preproc, '#pop'),
            include('jinja'),
        ],

        'double-string': [
            (r'"', String.Double, '#pop'),
            # Quoted strings decode the standard control escapes plus
            # \\ and \"; unknown escapes are preserved.
            (r'\\.', String.Escape),
            include('jinja-markup'),
            (r'[^"\\{]+', String.Double),
            (r'\{', String.Double),
        ],

        'byte-string': [
            (r'"', String.Double, '#pop'),
            # Byte strings decode \xHH plus \n, \t, \r, \0, \\ and \".
            (r'\\x[0-9a-fA-F]{2}', String.Escape),
            (r'\\.', String.Escape),
            (r'[^"\\]+', String.Double),
        ],

        'jinja-markup': [
            (r'\{\{', String.Interpol, 'jinja-expression'),
            (r'\{%', Comment.Preproc, 'jinja-statement'),
            (r'\{#[\s\S]*?#\}', Comment.Preproc),
        ],

        # Raw string bodies, one state per delimiter length.
        **{
            'raw-string-%d' % n: [
                ('"' + '#' * n, String, '#pop'),
                include('jinja-markup'),
                (r'[^"{]+', String),
                (r'["{]', String),
            ]
            for n in range(1, _MAX_HASHES + 1)
        },

        # Backtick string bodies, one state per delimiter length.
        **{
            'backtick-string-%d' % n: [
                (r'(?<!`)`{%d}(?!`)' % n, String.Backtick, '#pop'),
                # Backtick strings share the normal string escapes and
                # add \` and \$ for literal backticks and literal
                # interpolation starts.
                (r'\\.', String.Escape),
                (r'\$\{', String.Interpol, 'interpolation'),
                (r'[^\\`$]+', String.Backtick),
                (r'[`$]', String.Backtick),
            ]
            for n in range(1, _MAX_TICKS + 1)
        },
    }
