from typing import List
from typing import Callable

from core.BICDataElement import BICDataElement
from core.BICDataElement import BICElementFactory
from core.BICDefinitions import bic_message_types as BIC_messages

import datetime

class BICMessage:

    factory = BICElementFactory()
    CalculateFn = Callable[[str], str]

    def __init__( self, message_header, message_type, name: str = None, iso_data_elements: List[BICDataElement] = [] ):

        if message_type not in BIC_messages:
            raise ValueError( f"An error occurred: The msg_type '{message_type}' is not a valid ISO meesage.")

        self.__message_header = message_header if message_header else None
        self.__message_type = message_type
        self.__name = name if name else BIC_messages[ self.__message_type ]
        self.__data_elements = iso_data_elements.copy() if iso_data_elements else {key: None for key in range(1, 129)}
        
    def __str__( self ):
        data_elements_str = ""
        for data_element in self.__data_elements.values():
            if data_element != None:
                data_elements_str += str( data_element ) + "\n" 
        return f"ISO Message { self.__message_type }, { self.__name }.\n{ data_elements_str }"

    def show( self ): 
        print( str( self ) )

    def get_bitmap( self, primary_bitmap: bool = False, secondary_bitmap: bool = False, format: str = "hexa" ):
        if primary_bitmap and secondary_bitmap:
            raise ValueError("An error occurred: You cannot provide both primary_bitmap and secondary_bitmap.")
        if format not in {"hexa", "binary"}:
            raise ValueError("An error occurred: format must be 'hexa' or 'binary'")

        bitmap = [0] * 64
        for key, data_element in sorted( self.__data_elements.items()):
            if data_element != None:        
                num = data_element.get_number()
                if primary_bitmap and num in range(1, 65):
                    bitmap[num - 1] = 1
                elif secondary_bitmap and num in range(65, 129):
                    bitmap[num - 65] = 1

        if ( format == "hexa" ):
            hex_string = ""
            for i in range(0, len( bitmap ), 4):
                group = bitmap[i:i+4]
                hex_digit = hex( int( "".join( map( str, group ) ), 2 ) )[2:]
                hex_string += hex_digit
            return hex_string.upper()

        if ( format == "binary" ):
            return ''.join(map( str, bitmap) )
        
    def add_data_element( self, data_element: BICDataElement ):
        self.__data_elements[ data_element.get_number() ] = data_element

    def add_element( self, number, name, data_type, length_type, offset, value ):
        self.add_data_element( self.factory.get_element( number, name, data_type, length_type, offset, value) )

    def get_data_element( self, number: int ):
        return self.__data_elements[ number ]

    def get_all_data_elements( self ):
        return self.__data_elements.copy()

    def remove_data_element( self, number: int ):
        try:
            return self.__data_elements.pop( number )
        except KeyError:
            raise ValueError( f"An error occurred: Dict is empty or number { number } is out of range.")

    def get_message( self ) -> bytes:
        message = self.__message_header if self.__message_header else ""
        message += self.__message_type
        message += self.get_bitmap(primary_bitmap=True)

        self.remove_data_element(1)
        secondary_bitmap = self.get_bitmap( secondary_bitmap=True )
        if secondary_bitmap != "0000000000000000":
            message += secondary_bitmap

        for key, data_element in self.__data_elements.items():
            if data_element == None:
                continue
            message += data_element.get_value()
        return message.encode('utf-8')
    
    def calculation_pipeline( self, key ) -> CalculateFn:

        de_calculation_table = {
        1:      [ calculate_bit_1 ],
        7:      [ calculate_bit_7 ],
        12:     [ calculate_bit_12 ],
        13:     [ calculate_bit_13 ],
        }

        def data_element_calculation(value: str) -> str:
            for calculate in de_calculation_table[ key ]:
                return calculate()
        return data_element_calculation

def calculate_bit_1() -> str:
    return "0000000000000000"

def calculate_bit_7() -> str:
    current_time = datetime.datetime.now()
    return current_time.strftime("%m%y%H%M%S")

def calculate_bit_12() -> str:
    current_time = datetime.datetime.now()
    return current_time.strftime("%H%M%S")

def calculate_bit_13() -> str:
    current_time = datetime.datetime.now()
    return current_time.strftime("%m%y")

def calculate_bit_15() -> str:
    current_time = datetime.datetime.now()
    return current_time.strftime("%m%y")

def calculate_bit_16() -> str:
    current_time = datetime.datetime.now()
    return current_time.strftime("%m%y")

def calculate_bit_17() -> str:
    current_time = datetime.datetime.now()
    return current_time.strftime("%m%y")
