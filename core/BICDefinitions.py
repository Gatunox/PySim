
bic_message_types = {
    "0100": "Authorization Request",
    "0110": "Authorization Response",
    "0120": "Authorization Advice",
    "0121": "Authorization Advice",
    "0130": "Issuer Response to Authorization Advice",
    "0200": "Acquirer Financial Request",
    "0210": "Issuer Response to Financial Request",
    "0220": "Acquirer Financial Advice",
    "0221": "Acquirer Financial Advice Repeat",
    "0230": "Issuer Response to Financial Advice",
    "0320": "Batch Upload",
    "0330": "Batch Upload Response",
    "0400": "Acquirer Reversal Request",
    "0420": "Acquirer Reversal Advice",
    "0430": "Acquirer Reversal Advice",
    "0510": "Batch Settlement Response",
    "0800": "Network Management Request",
    "0810": "Network Management Response",
    "0820": "Network Management Advice"
    }



bic_data_element_data_types = {
    "a":        "Alpha, including blanks",
    "n":        "Numeric values only",
    "a/n":      "All alpha or all numeric",
    "x+n":      "Numeric (amount) values, where x byte is either 'C' to indicate Credit value, or 'D' Debit value",
    "s":        "Special characters only",
    "an":       "Alphanumeric",
    "as":       "Alpha & special characters only",
    "ns":       "Numeric and special characters only",
    "ans":      "Alphabetic, numeric and special characters",
    "anp":      "Alphabetic, numeric and pad characters",
    "b":        "Binary data",
    "p":        "Pad character, space",
    "z":        "Tracks 2 and 3 code set as defined in ISO/IEC 7813 and ISO/IEC 4909 respectively",
    }

bic_data_element_length_types = {
    "fixed":    "fixed lenght",
    ".":        "Variable field length indicator, each . indicating a digit.",
    "..":       "Variable field length indicator, each . indicating a digit.",
    "...":      "Variable field length indicator, each . indicating a digit.",
    }



bic_data_element_definitions = {
    1:      [[ "SECONDARY-BITMAP",                           "an",           "fixed",          16 ]],
    2:      [[ "PAN",                                        "n",            "..",             19 ],
             [ "PAN.LEN",                                    "n",            "fixed",           2 ],
             [ "PAN.DATA",                                   "n",            "fixed",          19 ],
             [ "PAN.ATM",                                    "n",            "fixed",          19 ],
             [ "PAN.ATM.ID",                                 "n",            "fixed",           2 ],
             [ "PAN.ATM.CODE",                               "n",            "fixed",           2 ],
             [ "PAN.ATM.VALUE",                              "n",            "fixed",           2 ],
             [ "PAN.ATM.FILLER",                             "n",            "fixed",          13 ],
             [ "PAN.POS",                                    "n",            "fixed",          19 ],
             [ "PAN.POS.DESCRIPTION",                        "n",            "fixed",          12 ],
             [ "PAN.POS.FILLER",                             "n",            "fixed",           7 ]],
    3:      [[ "PROCESSING-CODE",                            "an",           "fixed",           6 ]],
    4:      [[ "TRAMSACTION-AMOUNT",                         "n",            "fixed",          12 ]],
    5:      [[ "SETTLEMENT-AMOUNT",                          "n",            "fixed",          12 ]],
    6:      [[ "BILLING-AMMOUNT",                            "n",            "fixed",          12 ]],
    7:      [[ "TRANSMISSION-DATE-&-TIME",                   "n",            "fixed",          10 ]],
    11:     [[ "STAN",                                       "n",            "fixed",           6 ]],
    12:     [[ "Local transaction time (hhmmss)",            "n",            "fixed",           6 ]],
    13:     [[ "Local transaction date (MMDD)",              "n",            "fixed",           4 ]],
    17:     [[ "Capture date",                               "n",            "fixed",           4 ]],
    22:     [[ "Point of service entry mode",                "n",            "fixed",           3 ]],
    32:     [[ "Acquiring institution identification code",  "n",            "..",             11 ]],
    35:     [[ "Track 2 data",                               "z",            "..",             37 ]],
    37:     [[ "Retrieval reference number",                 "an",           "fixed",          12 ]],
    39:     [[ "Response code",                              "an",           "fixed",           2 ]],
    41:     [[ "Card acceptor terminal identification",      "ans",          "fixed",           8 ]],
    42:     [[ "Card acceptor identification code",          "ans",          "fixed",          15 ]],
    43:     [[ "Card acceptor name/location",                "ans",          "fixed",          40 ]],
    48:     [[ "Additional data",                            "an",           "...",           200 ]],
    49:     [[ "Currency code, transaction",                 "a/n",          "fixed",           3 ]],
    52:     [[ "Personal identification number data",        "an",           "fixed",          16 ]],
    54:     [[ "Additional amounts",                         "an",           "...",           120 ]],
    60:     [[ "Reserved (national)",                        "ans",          "...",           100 ]],
    62:     [[ "Reserved (private)",                         "ans",          "...",           100 ]],
    123:    [[ "Reserved for private use",                   "ans",          "...",           999 ]],
    124:    [[ "Reserved for private use",                   "ans",          "...",           999 ]],
    126:    [[ "Reserved for private use",                   "ans",          "...",           999 ]]
    }

