from typing import List
from lib.iso_elements import ISODataElement
from lib.iso_message import ISOMessage
import codecs

class MDSMessage(ISOMessage):
    def __init__(self, message_type, data_elements: List[ISODataElement] = [], description: str = None):
        super().__init__(message_type, data_elements, description)
    
    def convert_to_String(self, byte_array):
        return byte_array.hex().upper()
    
    def encode_To_EBCDIC(self, string_array):
        return codecs.encode( string_array, 'cp500' )
    
    def get(self):
        message = self.convert_to_String( self.encode_To_EBCDIC( self._ISOMessage__message_type ) )
        message += self.get_bitmap(primary_bitmap=True)
        
        self.remove_data_element( 1 )
        secondary_bitmap = self.get_bitmap( secondary_bitmap=True )
        if secondary_bitmap != "0000000000000000":
             message += secondary_bitmap

        for data_element in self._ISOMessage__data_elements:
            if data_element == None:
                continue
            message += self.convert_to_String( self.encode_To_EBCDIC ( data_element.get() ) )
        return message 
    
    def getASCII( self ):
        message = self.__message_type
        message += self.get_bitmap(primary_bitmap=True)

        self.remove_data_element(1)
        secondary_bitmap = self.get_bitmap( secondary_bitmap=True )
        if secondary_bitmap != "0000000000000000":
            message += secondary_bitmap

        for key, data_element in self.__data_elements.items():
            if data_element == None:
                continue
            message += data_element.get()
        return message

          

# de1 = ISODataElement(1, value="1", description="Demo Data_element")
# de2 = ISODataElement(2, value="4562900123456789123", description="Demo Data_element")
# de3 = ISODataElement(3, value="3", description="Demo Data_element")
# de4 = ISODataElement(4, value="4", description="Demo Data_element")
# de5 = ISODataElement(5, value="5", description="Demo Data_element")
# de65 = ISODataElement( 65, value="65", description="Demo Data_element" ) 
# 
# # de_list = [de1, de2, de3, de4, de5, de65]
# #obj = MDSMessage("0200", de_list, description="Purchase Online")
# 
# obj = MDSMessage("0200",  description="Purchase Online")
# obj.add_data_element(de3)
# obj.add_data_element(de4)
# obj.add_data_element(de5)
# obj.add_data_element(de1)
# obj.add_data_element(de2)
# obj.add_data_element(de65)
# obj.show()
# print("Message = " + obj.getEBCDIC() )
# print(f"{obj}")