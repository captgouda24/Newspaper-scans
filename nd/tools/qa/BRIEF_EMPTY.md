# Are these pages of the R. G. Dun Reference Book firm listings or something else?

A program that transcribes the firm listings of the book found NO firms on the scan images in your list. For each
image, look at it and say whether that is right.

## The images
- Your list names image files in the `over/` folder beside your list file. Each is one scan: a two-page spread (left and right
  printed page), reduced to one fifth of its size. View them with the Read tool. They are local files; do not
  download anything. You cannot read the small type at this size and do not need to: judge by the layout and by
  the large type (page headings, running heads).
- A **firm listing page** looks like this: five narrow columns of dense small type filling the page, each line ending
  in short rating codes at the right edge of its column, with bold town headings scattered through the columns and a
  running head at the top naming a state or a city.
- Pages that are NOT firm listings, for example: a state map (often a whole spread, or a map across the top with
  an index below it); a list of counties and county seats; a bank directory ("BANKS AND BANKERS", fewer and wider
  columns, entries of several lines each); collection laws or other running text in wide columns; a title page,
  key to ratings, index, advertisement, or blank page; a page too damaged or too badly scanned to hold listings.

## Answer
Exactly one line per image, nothing else:
`<file name> | left: <listing|not listing|part listing> | right: <listing|not listing|part listing> | <what each page is, in a few words>`
Use `part listing` when a page has firm-listing columns on part of it (for example a map at the top and listing
columns below, or the last few lines of a state's list followed by blank space). Be careful with bank directories:
they are not firm listings.
Do not write or edit any file and do not start subagents.
