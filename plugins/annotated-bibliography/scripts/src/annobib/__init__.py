"""
annobib: the parts of the annotated bibliography that code can guarantee.

It finds each source's file, extracts its text page by page, says whether the
text is fit to work from, checks every quotation against it, checks that the
agents' files are complete, and renders the result. It never calls a language
model. What a source means is for the agents and the reader. Whether a
quotation stands in it, and on which page, is decided here.

Developed as "AB+" for two papers by Shawn Ross.
"""

__version__ = "0.1.0"
