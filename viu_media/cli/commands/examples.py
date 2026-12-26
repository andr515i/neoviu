download = """
\b
\b\bExamples:
  # Download all available episodes
  # multiple titles can be specified with -t option
  nviu download -t <anime-title> -t <anime-title>
  # -- or --
  nviu download -t <anime-title> -t <anime-title> -r ':'
\b
  # download latest episode for the two anime titles
  # the number can be any no of latest episodes but a minus sign
  # must be present
  nviu download -t <anime-title> -t <anime-title> -r '-1'
\b
  # latest 5
  nviu download -t <anime-title> -t <anime-title> -r '-5'
\b
  # download episode 3
  nviu download -t <anime-title> -r 3
\b
  # download episodes 3 to 7 (inclusive)
  nviu download -t <anime-title> -r 3-7
\b
  # download episode 13 onwards, or up to episode 12
  nviu download -t <anime-title> -r 13-
  nviu download -t <anime-title> -r :12
\b
  # combine ranges with commas
  nviu download -t <anime-title> -r 1,4-6
\b
  # merge subtitles with ffmpeg to mkv format; hianime tends to give subs as separate files
  # and dont prompt for anything
  # eg existing file in destination instead remove
  # and clean
  # ie remove original files (sub file and vid file)
  # only keep merged files
  nviu download -t <anime-title> --merge --clean --no-prompt
\b
  # EOF is used since -t always expects a title
  # you can supply anime titles from file or -t at the same time
  # from stdin
  echo -e "<anime-title>\\n<anime-title>\\n<anime-title>" | nviu download -t "EOF" -r <range> -f -
\b
  # from file
  nviu download -t "EOF" -r <range> -f <file-path>
"""
search = """
\b
\b\bExamples:
  # basic form where you will still be prompted for the episode number
  # multiple titles can be specified with the -t option
  nviu search -t <anime-title> -t <anime-title>
\b
  # binge all episodes with this command
  nviu search -t <anime-title> -r ':'
\b
  # watch latest episode
  nviu search -t <anime-title> -r '-1'
\b
  # watch episode 3, then episodes 3 to 5 (inclusive)
  nviu search -t <anime-title> -r 3
  nviu search -t <anime-title> -r 3-5
\b
  # binge from episode 13 onwards
  nviu search -t <anime-title> -r 13-
"""
