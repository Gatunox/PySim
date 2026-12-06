import re
from enum import Enum
from abc import abstractmethod
from typing import Callable
from typing import List
from typing import Type
from core.BICDefinitions import bic_data_element_data_types as BIC_data_types
from core.BICDefinitions import bic_data_element_length_types as BIC_length_types
from core.BICDefinitions import bic_data_element_definitions as BIC_element_definitions
from core.ElementFactory import ElementFactory
from core.ElementFactory import Element  

class BICElementFactory(ElementFactory):
     
     def get_element( self,
                      number: int = None, 
                      name: str = None,
                      data_type: str = None,
                      length_type: str = None,
                      lenght: int = None,
                      value: str = None ) -> Element:
        return BICDataElement( number, name, data_type, length_type, lenght, value )

 
class BICDataElement(Element):

    ValidatorFn = Callable[[str], bool]
    
    def __init__( self, 
                  number: int,
                  name: str = None,
                  data_type: str = None,
                  length_type: str = None, 
                  length: int = None,
                  value: str = None,
                  validation_list: List = None,
                  data_types: dict = None,
                  length_typs: dict = None,
                  element_definitions: dict = None,
                  ):
        
        self.__validation_list = validation_list
        self.__bic_data_types = data_types if data_types else BIC_data_types
        self.__bic_length_typs = length_typs if length_typs else BIC_length_types
        self.__bic_element_definitions = element_definitions if element_definitions else BIC_element_definitions

        try:
            dict_entry = self.__bic_element_definitions[ number ]
        except KeyError:
            raise ValueError( f"An error occurred: The number '{ number }' is not a valid ISO data element number.")
        
        list_length = len( dict_entry[0] )
        self.__default_name = dict_entry[0][0] if list_length == 4 else None
        self.__default_data_type = dict_entry[0][1] if list_length == 4 else None
        self.__default_length_type = dict_entry[0][2] if list_length == 4 else None
        self.__default_length = dict_entry[0][3] if list_length == 4 else None
        
        #self.__validation_list = self.__validate_pipeline()        
        self.__number = number
        self.__name = name[:50] if name else self.__default_name
        self.__data_type = data_type if data_type else self.__default_data_type
        self.__length_type = length_type if length_type  else self.__default_length_type
        self.__length = length if length else self.__default_length
        self.__value = value[:self.__length] if value else ""

        if self.__default_data_type == None:
            raise ValueError( f"An error occurred: The default data type is not set.")
        if self.__default_length_type == None:
            raise ValueError( f"An error occurred: The default length type is not set.")
        if self.__default_length == None:
            raise ValueError( f"An error occurred: The default length is not set.")
        if self.__number not in range(1, 129):
            raise ValueError( f"An error occurred: The element number is not valid.")
        if self.__data_type == None:
            raise ValueError( f"An error occurred: The data type is not set.")
        if self.__length_type == None:
            raise ValueError( f"An error occurred: The length type is not set.")
        if self.__length == None:
            raise ValueError( f"An error occurred: The length is not set.")
        if self.__value == "":
            raise ValueError( f"An error occurred: The value is empty")
        if self.__data_type and self.__data_type not in self.__bic_data_types:
            raise ValueError( f"An error occurred: The content type '{ data_type }' is not a valid ISO content type.")
        if self.__length_type and self.__length_type not in self.__bic_length_typs:
            raise ValueError( f"An error occurred: The length '{ length_type }' is not a valid ISO length type.")
        if self.__length < 1 or self.__default_length < 1:
            raise ValueError( f"An error occurred: The length must be greater then zero")
        if self.__length_type == "fixed" and self.__length != self.__default_length and length == None:
            raise ValueError( f"An error occurred: The length '{length}' is not a valid ISO length for element {number}")
        self.validate_element( value )

    def __str__(self):
        return f"ISO Data_element {self.__number}, "\
               f"{ self.__name }, "\
               f"{ self.__data_type }, "\
               f"{ self.__length_type }, "\
               f"{ self.__length }, "\
               f"{ self.__value }."
    
    def __eq__(self, other):
        if isinstance(other, BICDataElement):
            return self.__number == other.__number
        return False

    def show_element(self):
        print(f"BIC Data_element { self.__number }, "\
              f"{ self.__name }.")

    def get_number( self ):
        return self.__number
    
    def get_name( self ):
        return self.__name

    def get_data_type( self ):
        return self.__data_type

    def get_length_type( self ):
        return self.__length_type

    def get_length( self ):
        return self.__length

    def get_value( self ):
        if self.__length_type == "fixed":
            return self.__value.ljust(self.__length)
        else:            
            count_dot = self.__length_type.count('.')
            return str(self.__length).zfill( count_dot ) + str(self.__value)[:self.__length]
        
    @classmethod
    def get_iso_definition( cls: Type['BICDataElement'], data_element_number ) -> List:
        try:
            return cls.__bic_element_definitions[ data_element_number ]
        except KeyError:
            raise ValueError( f"An error occurred: The number '{ data_element_number }' is not a valid ISO data element number.")

    def validate_element( self, value: str ):
        if not self.__is_valid_content_type():
            raise ValueError( f"An error occurred: The content type is invalid, verify the content type and value for element { self.__number }." )
        if not self.__is_valid_length():
            raise ValueError( f"An error occurred: The lenght is invalid, verify length type, lenght and value for element { self.__number }." )
        if not self.__is_validation_list_successful( value ):
            raise ValueError( f"An error occurred: Additional validation funtion failed for element { self.__number }.")  
        
    def __is_validation_list_successful(self, value: str ):
        if self.__validation_list == None:
            return True
        for func in self.__validation_list:
            if not func( value ):
                return False
        return True

    def __is_valid_length(self):
        if self.__length_type == "fixed" and self.__length != len( self.__value):
            return False
        if self.__length_type != "fixed" and self.__length < len( self.__value):
            return False
        if self.__length_type == "." and self.__length > 9:
            return False
        if self.__length_type == ".." and self.__length > 99:
            return False
        if self.__length_type == "..." and self.__length > 999:
            return False
        return True
    
    def __is_valid_content_type(self):
        if self.__data_type == "b":
            pattern = r'^[01]+$'
            if not re.match( pattern, self.__value ):
                return False
        if self.__data_type == "n" and not self.__value.isdigit():
            return False
        if self.__data_type == "x+n":
            pattern = r"^[CD]\d+$"
            if not re.match( pattern, self.__value):
                return False
        if self.__data_type == "ns":
            pattern = r"^[0-9\s]+$"
            if not re.match( pattern, self.__value):
                return False
        if self.__data_type == "an":
            pattern = r"^[a-zA-Z0-9]+$"
            if not re.match( pattern, self.__value):
                return False
        if self.__data_type == "ans":
            pattern = r"^[a-zA-Z0-9\s]+$"
            if not re.match( pattern, self.__value):
                return False
        if self.__data_type == "a/n":
            if not self.__value.isdigit() and not self.__value.isalpha():
                return False
        return True

def is_primary_binary(  value ):
    if len(value) == 64:
        return is_binary( value )
    elif len(value) == 16:
        return is_hexadecimal( value )
    else:
        return False
    
def is_binary( value ):
    binary_pattern = r'^[01]+$'
    return bool( re.match( binary_pattern, value ) )

def is_hexadecimal( value ):
    hex_pattern = r'^[0-9a-fA-F]+$'
    return bool( re.match( hex_pattern, value ) )

def is_numeric( value ):
    return value.isnumeric()

def is_valid_card_length( value ):
    return len(value) < 20

def is_alpha_numeric( value ):
    return value.isalnum()

def is_processing_code(  value ):
    return is_tran_code( value[:2] ) and is_account( value[2:4] ) and is_account( value[4:] )

def is_tran_code( value ):
    tran_list = ["00", "10","30", "31", "71", "72", "76"]
    return value in tran_list

def is_account( value ):
    account_list = ["00", "07", "10", "15", "20"]
    return value in account_list


# zeros = "0" * 16
# obj1 = BICDataElement( 1, length=16 ,value=zeros)
# obj1.show_element()
# functions_to_execute = [is_numeric, is_valid_card_length ]
# obj2 = BICDataElement( 2, name="Demo Data_element", length=16, value="1234567890123456789", validation_list=functions_to_execute)
# #obj2.set("2234567890123456789")
# obj2.show_element()
# obj3 = BICDataElement( 3 , value = "711020" )
# obj3.show_element()
# 
# #print(BICDataElement.get_iso_definition(2))
# print(f"{obj1}")
# print(f"{obj2}")
# print(f"{obj3}")