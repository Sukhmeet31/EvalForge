CREATE TABLE inventory (id TEXT PRIMARY KEY, name TEXT NOT NULL, quantity INTEGER NOT NULL, reorder INTEGER NOT NULL);
INSERT INTO inventory VALUES ('sku-a','Cable',2,0),('sku-b','Hub',5,1),('sku-c','Dock',0,0);
CREATE TABLE metadata (key TEXT PRIMARY KEY,value TEXT NOT NULL);
INSERT INTO metadata VALUES ('owner','Warehouse A');
