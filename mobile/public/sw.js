self.addEventListener('push',event=>{
 const msg=event.data?.json()?.data;
 if(msg?.body)event.waitUntil(self.registration.showNotification(msg.title,{body:msg.body,icon:'/192.png'}));
});
self.addEventListener('notificationclick',event=>{
 event.notification.close();
 event.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(list=>list.length?list[0].focus():clients.openWindow('/')));
});
