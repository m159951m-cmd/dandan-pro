package main

import (
	"encoding/json"
	"fmt"
	web "github.com/SherClockHolmes/webpush-go"
	"io"
	"net/http"
	"os"
	"strings"
	"time"
)

type Task struct {
	Generate                     bool
	Private, Public, Title, Body string
	Sub                          web.Subscription
}

func main() {
	var t Task
	if json.NewDecoder(io.LimitReader(os.Stdin, 16384)).Decode(&t) != nil {
		os.Exit(1)
	}
	if t.Generate {
		sk, pk, err := web.GenerateVAPIDKeys()
		if err != nil {
			os.Exit(1)
		}
		json.NewEncoder(os.Stdout).Encode(map[string]string{"private": sk, "public": pk})
		return
	}
	if !strings.HasPrefix(t.Sub.Endpoint, "https://fcm.googleapis.com/") {
		os.Exit(1)
	}
	payload, _ := json.Marshal(map[string]any{"data": map[string]string{"title": t.Title, "body": t.Body}})
	r, err := web.SendNotification(payload, &t.Sub, &web.Options{Subscriber: "https://dandan-pro.web.app", VAPIDPublicKey: t.Public, VAPIDPrivateKey: t.Private, TTL: 180, Urgency: web.UrgencyHigh, HTTPClient: &http.Client{Timeout: 7 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}})
	if err != nil {
		os.Exit(1)
	}
	r.Body.Close()
	fmt.Println(r.StatusCode)
}
